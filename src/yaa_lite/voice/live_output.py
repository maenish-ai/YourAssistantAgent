"""Bounded playback into an explicitly configured Windows audio endpoint."""
from __future__ import annotations

from argparse import ArgumentParser
from array import array
from time import monotonic

PCM_RATE = 48_000
PCM_FRAME_BYTES = 2
PCM_MAX_BYTES = PCM_RATE * PCM_FRAME_BYTES * 10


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


def _output_settings(audio, output_name):
    index, device = select_device(audio, output_name, "output")
    return {
        "device": index, "samplerate": PCM_RATE,
        "channels": min(2, device["max_output_channels"]), "dtype": "int16",
    }


def check_output_route(audio, output_name):
    """Verify the exact streaming configuration without starting playback."""
    settings = _output_settings(audio, output_name)
    stream = audio.RawOutputStream(**settings)
    stream.close()
    return settings["channels"]


def play_pcm(audio, output_name, read, length, cancelled):
    """Read and play little-endian mono PCM16, returning bytes written."""
    if type(length) is not int or not 0 < length <= PCM_MAX_BYTES or length % PCM_FRAME_BYTES:
        raise ValueError("Live audio requires a bounded, whole-frame PCM length.")
    if cancelled():
        raise InterruptedError("Live audio stopped.")
    settings = _output_settings(audio, output_name)
    channels = settings["channels"]
    deadline = monotonic() + 12
    received = 0
    pending = b""
    if cancelled():
        raise InterruptedError("Live audio stopped.")
    with audio.RawOutputStream(**settings) as stream:
        try:
            while received < length:
                if cancelled() or monotonic() >= deadline:
                    raise InterruptedError("Live audio stopped or expired.")
                requested = min(1920, length - received)
                block = read(requested)
                if not block:
                    raise EOFError("The audio sender disconnected.")
                if len(block) > requested:
                    raise ValueError("The audio reader exceeded the requested byte count.")
                received += len(block)
                block = pending + block
                aligned = len(block) & ~1
                pending = block[aligned:]
                block = block[:aligned]
                if channels == 2:
                    samples = memoryview(block).cast("h")
                    stereo = array("h", [0]) * (len(samples) * 2)
                    stereo[::2] = array("h", samples)
                    stereo[1::2] = stereo[::2]
                    block = stereo.tobytes()
                if cancelled() or monotonic() >= deadline:
                    raise InterruptedError("Live audio stopped or expired.")
                if block:
                    stream.write(block)
            # A stop during the final write must abort buffered output as well.
            if cancelled() or monotonic() >= deadline:
                raise InterruptedError("Live audio stopped or expired.")
        except BaseException:
            stream.abort()
            raise
    return received



def main():
    parser = ArgumentParser(description="Check whether a named Windows WASAPI output can open for live PCM.")
    parser.add_argument("--check-output", required=True, help="Exact WASAPI playback endpoint name")
    args = parser.parse_args()
    try:
        import sounddevice

        channels = check_output_route(sounddevice, args.check_output)
    except ImportError:
        parser.exit(1, "Live audio preflight failed. Install the sounddevice and PortAudio runtime.\n")
    except Exception:
        parser.exit(1, "Live audio preflight failed. Check the endpoint name and its 48 kHz PCM support.\n")
    print(f"Opened named WASAPI endpoint at {PCM_RATE} Hz, PCM16, {channels} channel(s). Playback was not started.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
