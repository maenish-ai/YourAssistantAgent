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
    assert [device["name"] for _, device in route.wasapi_outputs(audio)] == ["Cable", "Speakers"]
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
