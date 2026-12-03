from types import SimpleNamespace

import pytest

from yaa_lite.voice import cloud_service


@pytest.fixture
def voice():
    return cloud_service.CloudVoiceService(SimpleNamespace())


def test_cancelled_transcription_does_not_open_file_or_network(monkeypatch, tmp_path, voice):
    monkeypatch.setattr(cloud_service, 'get_groq_api_key', lambda **_: pytest.fail("accessed key"))
    voice.cancel()
    with pytest.raises(cloud_service.VoiceCancelled):
        voice.transcribe_file(tmp_path / 'missing.wav')


def test_late_transcript_is_discarded_after_cancel_and_reset(monkeypatch, tmp_path, voice):
    audio = tmp_path / 'audio.wav'
    audio.write_bytes(b'synthetic audio')
    monkeypatch.setattr(cloud_service, 'get_groq_api_key', lambda **_: 'test-key')

    def post(*args, **kwargs):
        voice.cancel()
        voice.reset_cancel()
        return SimpleNamespace(
            status_code=200, ok=True, json=lambda: pytest.fail("decoded discarded transcript")
        )

    monkeypatch.setattr(cloud_service.requests, 'post', post)
    with pytest.raises(cloud_service.VoiceCancelled):
        voice.transcribe_file(audio)

    response = SimpleNamespace(status_code=200, ok=True, json=lambda: {'text': 'new recording'})
    monkeypatch.setattr(cloud_service.requests, 'post', lambda *args, **kwargs: response)
    assert voice.transcribe_file(audio) == 'new recording'


def test_cancellation_during_capture_discards_old_recording_after_reset(monkeypatch, voice):
    def capture(*args, **kwargs):
        voice.cancel()
        voice.reset_cancel()
        return SimpleNamespace(duration=1, peak_rms=100)

    monkeypatch.setattr(voice, '_record_wav', capture)
    monkeypatch.setattr(voice, 'transcribe_file', lambda *args, **kwargs: pytest.fail("uploaded old recording"))
    with pytest.raises(cloud_service.VoiceCancelled):
        voice.listen_once()
