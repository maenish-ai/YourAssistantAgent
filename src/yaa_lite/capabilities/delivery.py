"""Local create-only delivery for explicitly reviewed outputs."""
import os
from pathlib import Path
import tempfile
from uuid import uuid4


def publish(data: bytes, directory: Path, *, kind: str, current) -> Path:
    if kind not in ('translation', 'document', 'image') or current() is not True:
        raise ValueError('Delivery unavailable')
    suffix = {'translation': 'txt', 'document': 'docx', 'image': 'png'}[kind]
    folder = directory.resolve(strict=True)
    destination = folder / f'{kind}-{uuid4().hex}.{suffix}'
    stream = tempfile.NamedTemporaryFile(dir=folder, delete=False)
    temporary = Path(stream.name)
    try:
        with stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
            stream.seek(0)
            if stream.read(len(data) + 1) != data:
                raise OSError('File verification failed')
        if current() is not True:
            raise ValueError('Session changed')
        os.link(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)
    return destination
