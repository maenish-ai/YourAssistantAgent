"""Test explicitly named Windows WASAPI playback and optional capture endpoints."""
from argparse import ArgumentParser
from array import array
from math import cos, pi, sin
import sys
from threading import Event


def wasapi_devices(audio, direction):
    devices = audio.query_devices()
    return [
        (index, device)
        for host in audio.query_hostapis()
        if host["name"] == "Windows WASAPI"
        for index in host["devices"]
        if (device := devices[index])[f"max_{direction}_channels"] > 0
    ]


def select_device(audio, name, direction):
    matches = [(index, device) for index, device in wasapi_devices(audio, direction) if device["name"] == name]
    if len(matches) != 1:
        raise ValueError(f"The exact WASAPI {direction} name must match one device. Run --list again.")
    return matches[0]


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


def verify_capture_route(audio, output_name, input_name):
    output_index, output = select_device(audio, output_name, "output")
    input_index, _ = select_device(audio, input_name, "input")
    rate = int(output["default_samplerate"])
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


def main():
    parser = ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--list", action="store_true", help="List WASAPI playback and capture endpoints without opening them.")
    mode.add_argument("--output", help="Exact name of the selected virtual cable playback output.")
    parser.add_argument("--input", help="Opt in to a brief, in-memory capture from this exact virtual cable input name.")
    args = parser.parse_args()
    if args.input is not None and args.output is None:
        parser.error("--input requires --output")
    if sys.platform != "win32":
        parser.exit(1, "This diagnostic requires Windows WASAPI.\n")
    try:
        import sounddevice
    except (ImportError, OSError) as exc:
        parser.exit(1, f"Could not load the sounddevice runtime: {exc}\n")
    try:
        if args.list:
            for direction in ("output", "input"):
                print(f"WASAPI {direction}:")
                devices = wasapi_devices(sounddevice, direction)
                for _, device in devices:
                    print(f"  {device['name']}")
                if not devices:
                    print("  (none found)")
        elif args.input is not None:
            verify_capture_route(sounddevice, args.output, args.input)
            print("The selected capture input detected both test tones. Browser delivery still needs a separate check.")
        else:
            play_test_tone(sounddevice, args.output)
            print("Test tone delivered to the selected playback output. Check the matching capture input.")
    except (sounddevice.PortAudioError, RuntimeError, ValueError, OSError) as exc:
        parser.exit(1, f"Audio route check failed: {exc}\n")


if __name__ == "__main__":
    main()
