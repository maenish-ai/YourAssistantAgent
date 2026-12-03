from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from threading import Event
from types import SimpleNamespace

import pytest

from yaa_lite.voice.relay_pcm import MAX_CHUNK_BYTES, MAX_CHUNKS, RelayPCMPlayback


@pytest.fixture
def output():
    events = []

    @contextmanager
    def stream(**settings):
        assert settings == {"device": 0, "samplerate": 48000, "channels": 1, "dtype": "int16"}
        events.append("opened")
        yield SimpleNamespace(write=events.append, abort=lambda: events.append("aborted"))

    audio = SimpleNamespace(
        query_devices=lambda: [{"name": "Virtual cable", "max_output_channels": 1}],
        query_hostapis=lambda: [{"name": "Windows WASAPI", "devices": [0]}],
        RawOutputStream=stream,
    )
    return audio, events


def test_identical_retries_do_not_replay_or_change_pcm(output):
    audio, events = output
    stream = RelayPCMPlayback(audio, "Virtual cable", 4)
    with pytest.raises(ValueError, match="contiguous"):
        stream.push(2, b"cd")
    assert stream.push(0, b"ab")
    assert not stream.push(0, b"ab")
    with pytest.raises(ValueError, match="did not match"):
        stream.push(0, b"zz")
    assert stream.push(2, b"cd")
    assert stream.complete and not events
    assert stream.run(playback_allowed=lambda: True) == 4
    assert events == ["opened", b"abcd"]
    assert not stream.push(2, b"cd")
    with pytest.raises(InterruptedError):
        stream.run(playback_allowed=lambda: True)


def test_relay_clip_limit_rejects_overflow_without_starting_audio(output):
    audio, events = output
    stream = RelayPCMPlayback(audio, "Virtual cable", MAX_CHUNK_BYTES + 2)
    with pytest.raises(ValueError, match="size"):
        stream.push(0, bytes(MAX_CHUNK_BYTES + 2))
    assert stream.push(0, bytes(MAX_CHUNK_BYTES))
    with pytest.raises(ValueError, match="declared length"):
        stream.push(MAX_CHUNK_BYTES, bytes(4))
    with pytest.raises(ValueError, match="incomplete"):
        stream.run(playback_allowed=lambda: True)
    assert not events
    assert stream.push(MAX_CHUNK_BYTES, bytes(2))
    assert stream.complete


def test_tiny_chunks_have_bounded_metadata(output):
    audio, events = output
    stream = RelayPCMPlayback(audio, "Virtual cable", 2 * (MAX_CHUNKS + 1))
    for offset in range(0, 2 * MAX_CHUNKS, 2):
        assert stream.push(offset, bytes(2))
    with pytest.raises(ValueError, match="too many"):
        stream.push(2 * MAX_CHUNKS, bytes(2))
    stream.cancel()
    stream.cancel()
    with pytest.raises(InterruptedError):
        stream.run(playback_allowed=lambda: True)
    assert not events


def test_cancel_during_playback_aborts_buffered_output(output):
    audio, events = output
    stream = RelayPCMPlayback(audio, "Virtual cable", 4)
    assert stream.push(0, b"abcd")
    original = audio.RawOutputStream

    @contextmanager
    def cancel_after_write(**settings):
        with original(**settings) as underlying:
            def play(block):
                underlying.write(block)
                stream.cancel()
            yield SimpleNamespace(write=play, abort=underlying.abort)

    audio.RawOutputStream = cancel_after_write
    with pytest.raises(InterruptedError):
        stream.run(playback_allowed=lambda: True)
    assert events == ["opened", b"abcd", "aborted"]



def test_concurrent_cancel_and_finish_do_not_repeat_playback(output):
    audio, events = output
    stream = RelayPCMPlayback(audio, "Virtual cable", 4)
    assert stream.push(0, b"abcd")
    entered_write = Event()
    allow_return = Event()
    original = audio.RawOutputStream

    @contextmanager
    def blocking_write(**settings):
        with original(**settings) as underlying:
            def play(block):
                underlying.write(block)
                entered_write.set()
                if not allow_return.wait(timeout=3):
                    raise TimeoutError("Test did not release the output writer.")

            yield SimpleNamespace(write=play, abort=underlying.abort)

    audio.RawOutputStream = blocking_write
    with ThreadPoolExecutor(max_workers=1) as execute:
        playing = execute.submit(stream.run, playback_allowed=lambda: True)
        try:
            assert entered_write.wait(timeout=3)
            with pytest.raises(InterruptedError):
                stream.run(playback_allowed=lambda: True)
            stream.cancel()
        finally:
            allow_return.set()
        with pytest.raises(InterruptedError):
            playing.result(timeout=3)
    assert events == ["opened", b"abcd", "aborted"]
