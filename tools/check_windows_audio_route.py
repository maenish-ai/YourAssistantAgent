"""Test explicitly named Windows WASAPI playback and optional capture endpoints."""
from argparse import ArgumentParser
import sys

from yaa_lite.voice.audio_route_check import play_test_tone, verify_capture_route
from yaa_lite.voice.live_output import wasapi_devices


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
