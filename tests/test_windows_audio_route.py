from contextlib import contextmanager
from pathlib import Path
import importlib.util
from types import SimpleNamespace

import pytest


_spec = importlib.util.spec_from_file_location(
    "check_windows_audio_route", Path(__file__).resolve().parents[1] / "tools" / "check_windows_audio_route.py"
)
route = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(route)


@pytest.fixture
def audio():
    devices = [
        {"name": "Cable", "max_output_channels": 2, "default_samplerate": 48000},
        {"name": "Cable", "max_output_channels": 2, "default_samplerate": 48000},
        {"name": "Microphone", "max_output_channels": 0, "default_samplerate": 48000},
        {"name": "Speakers", "max_output_channels": 2, "default_samplerate": 48000},
    ]
    for device in devices:
        device["max_input_channels"] = int(device["name"] == "Microphone")
    calls = []

    @contextmanager
    def open_stream(**kwargs):
        calls.append(kwargs)
        yield SimpleNamespace(write=lambda data: calls.append(data) or False)

    return SimpleNamespace(
        devices=devices,
        calls=calls,
        query_devices=lambda: devices,
        query_hostapis=lambda: [
            {"name": "MME", "devices": [0]},
            {"name": "Windows WASAPI", "devices": [1, 2, 3]},
        ],
        RawOutputStream=open_stream,
    )


def test_tone_uses_only_explicit_wasapi_output(audio):
    assert [device["name"] for _, device in route.wasapi_devices(audio, "output")] == ["Cable", "Speakers"]
    route.play_test_tone(audio, "Cable")
    config, samples = audio.calls
    assert config == {"device": 1, "samplerate": 48000, "channels": 2, "dtype": "int16"}
    assert len(samples) == 48000 * 2
    assert any(samples)


@pytest.mark.parametrize("name", ["Missing cable", "Microphone", "Cab"])
def test_no_default_output_when_selection_is_invalid(audio, name):
    with pytest.raises(ValueError, match="exact WASAPI output name"):
        route.play_test_tone(audio, name)
    assert not audio.calls


def test_no_output_when_device_name_is_ambiguous(audio):
    audio.devices[3]["name"] = "Cable"
    with pytest.raises(ValueError, match="exact WASAPI output name"):
        route.play_test_tone(audio, "Cable")
    assert not audio.calls


@pytest.mark.parametrize("loopback", [True, False])
def test_capture_confirmation_uses_explicit_devices_and_requires_signal(audio, loopback):
    class CallbackStop(Exception):
        pass

    @contextmanager
    def exchange(**options):
        assert options["device"] == (2, 1)
        assert options["channels"] == (1, 2)
        assert options["samplerate"] == 48000
        frames = 441
        captured = bytes(frames * 2)
        for _ in range(190):
            played = bytearray(frames * 4)
            try:
                options["callback"](captured, played, frames, None, False)
            except CallbackStop:
                options["finished_callback"]()
                break
            if loopback:
                from array import array
                samples = array("h")
                samples.frombytes(played)
                captured = samples[::2].tobytes()
        else:
            pytest.fail("The capture did not stop at the configured frame limit.")
        yield

    audio.CallbackStop = CallbackStop
    audio.RawStream = exchange
    if loopback:
        route.verify_capture_route(audio, "Cable", "Microphone")
    else:
        with pytest.raises(RuntimeError, match="did not detect"):
            route.verify_capture_route(audio, "Cable", "Microphone")


def test_capture_rejects_wrong_pattern_or_order():
    rate = 48000
    first = route.tone(rate, 1, 660)
    second = route.tone(rate, 1, 1170)
    assert not route.heard_test_pattern(second + first, rate)
    assert not route.heard_test_pattern(first + first, rate)


def test_missing_capture_input_never_opens_stream(audio):
    with pytest.raises(ValueError, match="exact WASAPI input name"):
        route.verify_capture_route(audio, "Cable", "Wrong device")
    assert not audio.calls


def test_live_pcm_cancels_before_playing_bytes_read_after_stop(audio):
    from yaa_lite.voice.live_output import play_pcm

    stopped = False
    aborted = []

    @contextmanager
    def output_stream(**options):
        yield SimpleNamespace(write=lambda block: pytest.fail("played audio after cancellation"),
                              abort=lambda: aborted.append(True))

    def read(length):
        nonlocal stopped
        stopped = True
        return bytes(length)

    audio.RawOutputStream = output_stream
    with pytest.raises(InterruptedError):
        play_pcm(audio, "Cable", read, 1920, lambda: stopped)
    assert aborted == [True]
