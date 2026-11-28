"""Play a short test tone on an explicitly named Windows WASAPI output."""
from argparse import ArgumentParser
from array import array
from math import pi, sin
import sys


def wasapi_outputs(audio):
    devices = audio.query_devices()
    return [
        (index, device)
        for host in audio.query_hostapis()
        if host["name"] == "Windows WASAPI"
        for index in host["devices"]
        if (device := devices[index])["max_output_channels"] > 0
    ]


def play_test_tone(audio, name):
    matches = [(index, device) for index, device in wasapi_outputs(audio) if device["name"] == name]
    if len(matches) != 1:
        raise ValueError("The exact WASAPI output name must match one device. Run --list again.")
    index, device = matches[0]
    rate = int(device["default_samplerate"])
    channels = min(2, device["max_output_channels"])
    frames = rate // 2
    fade_frames = max(1, rate // 50)
    samples = array("h")
    for frame in range(frames):
        envelope = min(1, frame / fade_frames, (frames - 1 - frame) / fade_frames)
        sample = int(envelope * 1800 * sin(2 * pi * 660 * frame / rate))
        samples.extend([sample] * channels)

    with audio.RawOutputStream(device=index, samplerate=rate, channels=channels, dtype="int16") as stream:
        if stream.write(samples.tobytes()):
            raise RuntimeError("The audio output reported an underrun. Repeat the test before relying on the route.")


def main():
    parser = ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--list", action="store_true", help="List WASAPI playback outputs without opening them.")
    mode.add_argument("--output", help="Exact name of the selected virtual cable playback output.")
    args = parser.parse_args()
    if sys.platform != "win32":
        parser.exit(1, "This diagnostic requires Windows WASAPI.\n")
    try:
        import sounddevice
    except (ImportError, OSError) as exc:
        parser.exit(1, f"Could not load the sounddevice runtime: {exc}\n")
    try:
        if args.list:
            outputs = wasapi_outputs(sounddevice)
            if not outputs:
                parser.exit(1, "No WASAPI playback outputs were found.\n")
            for _, device in outputs:
                print(device["name"])
        else:
            play_test_tone(sounddevice, args.output)
            print("Test tone delivered to the selected playback output. Check the matching capture input.")
    except (sounddevice.PortAudioError, RuntimeError, ValueError, OSError) as exc:
        parser.exit(1, f"Audio route check failed: {exc}\n")


if __name__ == "__main__":
    main()
