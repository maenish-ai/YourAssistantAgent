from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from yaa_lite.voice.live_output import PCM_MAX_BYTES, play_pcm


@pytest.fixture
def output():
    writes, events = [], []

    @contextmanager
    def stream(**kwargs):
        events.append('opened')
        yield SimpleNamespace(write=writes.append, abort=lambda: events.append('aborted'))

    audio = SimpleNamespace(
        RawOutputStream=stream,
        query_devices=lambda: [{'name': 'Cable', 'max_output_channels': 1}],
        query_hostapis=lambda: [{'name': 'Windows WASAPI', 'devices': [0]}],
    )
    return audio, writes, events


@pytest.mark.parametrize('length', [0, 1, PCM_MAX_BYTES + 2, True])
def test_invalid_frame_length_never_opens_output(output, length):
    audio, writes, events = output
    with pytest.raises(ValueError, match='whole-frame'):
        play_pcm(audio, 'Cable', lambda n: bytes(n), length, lambda: False)
    assert not writes and not events


def test_oversized_read_aborts_without_writing(output):
    audio, writes, events = output
    with pytest.raises(ValueError, match='byte count'):
        play_pcm(audio, 'Cable', lambda n: bytes(n + 2), 2, lambda: False)
    assert events == ['opened', 'aborted']
    assert not writes


def test_fragmented_reads_reconstruct_whole_frames(output):
    audio, writes, events = output
    fragments = iter([b'a', b'bc', b'd'])
    assert play_pcm(audio, 'Cable', lambda n: next(fragments), 4, lambda: False) == 4
    assert writes == [b'ab', b'cd']
    assert events == ['opened']


def test_stop_during_final_write_aborts_buffered_output(output):
    audio, writes, events = output
    with pytest.raises(InterruptedError, match='stopped'):
        play_pcm(audio, 'Cable', lambda n: bytes(n), 2, lambda: bool(writes))
    assert events == ['opened', 'aborted']


def test_preflight_opens_exact_stream_and_closes_without_starting():
    from yaa_lite.voice.live_output import check_output_route

    events = []

    def stream(**options):
        events.append(options)
        return SimpleNamespace(close=lambda: events.append("closed"))

    audio = SimpleNamespace(
        RawOutputStream=stream,
        query_devices=lambda: [
            {"name": "Speakers", "max_output_channels": 2},
            {"name": "Selected output", "max_output_channels": 2, "default_samplerate": 44100},
        ],
        query_hostapis=lambda: [{"name": "Windows WASAPI", "devices": [0, 1]}],
    )

    assert check_output_route(audio, "Selected output") == 2
    assert events == [
        {"device": 1, "samplerate": 48000, "channels": 2, "dtype": "int16"},
        "closed",
    ]


def test_preflight_never_falls_back_to_another_device(output):
    from yaa_lite.voice.live_output import check_output_route

    audio, _, events = output
    with pytest.raises(ValueError, match="exact WASAPI"):
        check_output_route(audio, "Unavailable")
    assert not events



def test_already_cancelled_playback_never_enumerates_devices(output):
    audio, writes, events = output
    audio.query_devices = lambda: pytest.fail("queried the audio runtime after cancellation")
    with pytest.raises(InterruptedError, match="stopped"):
        play_pcm(audio, "Cable", lambda n: bytes(n), 2, lambda: True)
    assert not writes and not events
