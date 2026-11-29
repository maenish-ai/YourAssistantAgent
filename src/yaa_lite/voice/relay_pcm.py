"""In-memory staging and playback for an already-authorized relay audio clip."""
from __future__ import annotations

from hashlib import sha256
from io import BytesIO
from threading import Event, Lock

from .live_output import PCM_FRAME_BYTES, PCM_MAX_BYTES, play_pcm

MAX_CHUNK_BYTES = 48 * 1024
MAX_CHUNKS = 64


class RelayPCMPlayback:
    """One finite staged clip. The caller owns pairing, consent and worker lifetime."""

    def __init__(self, audio, output_name: str, length: int):
        if type(length) is not int or not 0 < length <= PCM_MAX_BYTES or length % PCM_FRAME_BYTES:
            raise ValueError("Relay PCM length must be bounded and frame-aligned.")
        self._audio = audio
        self._output_name = output_name
        self._length = length
        self._lock = Lock()
        self._cancelled = Event()
        self._received = 0
        self._buffer = BytesIO()
        self._closed = False
        self._accepted: dict[int, tuple[int, bytes]] = {}

    @property
    def complete(self) -> bool:
        with self._lock:
            return self._received == self._length and not self._closed

    def push(self, offset: int, chunk: bytes) -> bool:
        """Return True on acceptance and False on an identical repeated chunk."""
        if type(offset) is not int or offset < 0 or offset % PCM_FRAME_BYTES:
            raise ValueError("Invalid relay PCM offset.")
        if type(chunk) is not bytes or not 0 < len(chunk) <= MAX_CHUNK_BYTES or len(chunk) % PCM_FRAME_BYTES:
            raise ValueError("Invalid relay PCM chunk size.")
        if offset + len(chunk) > self._length:
            raise ValueError("Relay PCM chunk exceeds the declared length.")
        signature = (len(chunk), sha256(chunk).digest())
        with self._lock:
            if offset in self._accepted:
                if signature != self._accepted[offset]:
                    raise ValueError("Relay PCM retry did not match the accepted chunk.")
                return False
            if self._closed:
                raise InterruptedError("Relay PCM clip is closed.")
            if offset != self._received:
                raise ValueError("Relay PCM chunks must be contiguous.")
            if len(self._accepted) >= MAX_CHUNKS:
                raise ValueError("Relay PCM clip has too many chunks.")
            self._buffer.write(chunk)
            self._received += len(chunk)
            self._accepted[offset] = signature
            return True

    def cancel(self) -> None:
        self._cancelled.set()
        with self._lock:
            if not self._closed:
                self._closed = True
                self._buffer.close()

    def run(self, *, playback_allowed) -> int:
        """Play through the explicitly configured WASAPI output once."""
        with self._lock:
            if self._closed:
                raise InterruptedError("Relay PCM clip cannot start.")
            if self._received != self._length:
                raise ValueError("Relay PCM clip is incomplete.")
            self._closed = True
            buffer = self._buffer
            buffer.seek(0)
        with buffer:
            return play_pcm(self._audio, self._output_name, buffer.read, self._length,
                            lambda: self._cancelled.is_set() or not playback_allowed())
