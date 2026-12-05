"""Local WASAPI diagnostics using a bounded, generated audio pattern."""
from array import array
from math import cos, pi, sin
from threading import Event

from .live_output import select_device


def tone(rate, channels, frequency):
    frames = rate // 2
    fade_frames = max(1, rate // 50)
    samples = array("h")
    for frame in range(frames):
        envelope = min(1, frame / fade_frames, (frames - 1 - frame) / fade_frames)
        sample = int(envelope * 1800 * sin(2 * pi * frequency * frame / rate))
        samples.extend([sample] * channels)
    return samples.tobytes()


def play_test_tone(audio, name):
    index, device = select_device(audio, name, "output")
    rate = int(device["default_samplerate"])
    channels = min(2, device["max_output_channels"])
    with audio.RawOutputStream(device=index, samplerate=rate, channels=channels, dtype="int16") as stream:
        if stream.write(tone(rate, channels, 660)):
            raise RuntimeError("The audio output reported an underrun. Repeat the test before relying on the route.")


def heard_test_pattern(capture, rate):
    samples = memoryview(capture).cast("h")
    window = rate // 10
    frequency_index = 0
    frequencies = (660, 1170)
    for start in range(0, len(samples) - window + 1, window):
        block = samples[start:start + window]
        power = sum(value * value for value in block)
        if power < window * 25**2:
            continue
        phase = 2 * pi * frequencies[frequency_index] / rate
        real = sum(value * cos(phase * index) for index, value in enumerate(block))
        imag = sum(value * sin(phase * index) for index, value in enumerate(block))
        if 2 * (real * real + imag * imag) >= 0.7 * window * power:
            frequency_index += 1
            if frequency_index == len(frequencies):
                return True
    return False


def verify_capture_route(audio, output_name, input_name, *, samplerate=None):
    output_index, output = select_device(audio, output_name, "output")
    input_index, _ = select_device(audio, input_name, "input")
    rate = samplerate or int(output["default_samplerate"])
    channels = min(2, output["max_output_channels"])
    padding = bytes((rate // 3) * channels * 2)
    playback = padding + tone(rate, channels, 660) + tone(rate, channels, 1170) + padding
    capture = bytearray(len(playback) // channels)
    completion = Event()
    offset = 0
    stream_error = False

    def exchange(indata, outdata, frames, _time, status):
        nonlocal offset, stream_error
        if status:
            stream_error = True
        used = min(frames * 2, len(capture) - offset)
        capture[offset:offset + used] = indata[:used]
        outdata[:] = playback[offset * channels:(offset + used) * channels] + bytes((frames * 2 - used) * channels)
        offset += used
        if offset == len(capture):
            raise audio.CallbackStop

    with audio.RawStream(
        device=(input_index, output_index), samplerate=rate, channels=(1, channels),
        dtype="int16", callback=exchange, finished_callback=completion.set,
    ) as stream:
        if not completion.wait(5):
            stream.abort()
            raise RuntimeError("The audio capture check timed out.")
    if stream_error or offset != len(capture):
        raise RuntimeError("The audio stream was interrupted. Repeat the test.")
    if not heard_test_pattern(capture, rate):
        raise RuntimeError("The selected input did not detect the test tone sequence.")
