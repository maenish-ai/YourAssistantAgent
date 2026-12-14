"""Validate a static provider PNG and export only reviewed, re-encoded pixels."""
from dataclasses import dataclass, field
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
from struct import unpack
import zlib

from PIL import Image

from .delivery import publish
from .routing import Route

_SIGNATURE = b'\x89PNG\r\n\x1a\n'


@dataclass(frozen=True)
class ImageReview:
    provider_id: str
    size: tuple[int, int]
    source_digest: str
    output_digest: str
    remaining_units: int | None
    png: bytes = field(repr=False)


def _pixels(data, size):
    if (type(data) is not bytes or len(data) > 20 * 1024 * 1024 or not data.startswith(_SIGNATURE)
            or type(size) is not tuple or len(size) != 2
            or any(type(v) is not int or not 1 <= v <= 2048 for v in size)):
        raise ValueError('Unsupported PNG')
    # Strip ancillary metadata before any library can inflate or interpret it.
    out = bytearray(_SIGNATURE)
    pos = 8
    started = ended = False
    compressed = bytearray()
    for index in range(2048):
        if pos + 12 > len(data):
            break
        length, kind = unpack('>I4s', data[pos:pos + 8])
        end = pos + length + 12
        if end > len(data) or zlib.crc32(data[pos + 4:end - 4]) != int.from_bytes(data[end - 4:end], 'big'):
            raise ValueError('PNG checksum mismatch')
        payload = data[pos + 8:end - 4]
        if index == 0:
            if (kind != b'IHDR' or length != 13 or unpack('>II', payload[:8]) != size
                    or payload[8:] not in (b'\x08\x02\0\0\0', b'\x08\x06\0\0\0')):
                raise ValueError('Unexpected PNG format or dimensions')
            channels = 3 if payload[9] == 2 else 4
        elif kind == b'IDAT' and not ended:
            started = True
            compressed.extend(payload)
        elif kind in (b'tEXt', b'zTXt', b'iTXt', b'eXIf', b'pHYs', b'tIME', b'sRGB', b'gAMA', b'cHRM', b'iCCP'):
            ended = started
            pos = end
            continue
        elif kind == b'IEND' and length == 0 and started and end == len(data):
            out.extend(data[pos:end])
            expected = size[1] * (1 + size[0] * channels)
            stream = zlib.decompressobj()
            try:
                count = len(stream.decompress(compressed, expected + 1))
            except zlib.error as exc:
                raise ValueError('Invalid pixel stream') from exc
            if count != expected or not stream.eof or stream.unused_data:
                raise ValueError('Unexpected pixel data')
            try:
                with Image.open(BytesIO(out), formats=['PNG']) as image:
                    return image.copy()
            except OSError as exc:
                raise ValueError('Invalid PNG pixels') from exc
        else:
            raise ValueError('Unsupported PNG chunk')
        out.extend(data[pos:end])
        pos = end
    raise ValueError('Incomplete or excessive PNG chunks')


def deliver_image(route: Route, data: bytes, size: tuple[int, int], *, current, review) -> Path | None:
    """Trusted adapter supplies its selected route, session guard and local review callback."""
    if (type(route) is not Route or type(route.provider_id) is not str
            or not re.fullmatch(r'[a-zA-Z0-9._-]{1,96}', route.provider_id)
            or (route.remaining_units is not None and
                (type(route.remaining_units) is not int or route.remaining_units < 0))):
        raise ValueError('Invalid image source')
    if current() is not True:
        return None
    image = _pixels(data, size)
    output = BytesIO()
    image.save(output, format='PNG')
    png = output.getvalue()
    item = ImageReview(route.provider_id, size, sha256(data).hexdigest(), sha256(png).hexdigest(),
                       route.remaining_units, png)
    if current() is not True:
        return None
    folder = review(item)
    if folder is None or current() is not True:
        return None
    if not isinstance(folder, Path) or not folder.is_absolute():
        raise ValueError('Explicit destination required')
    return publish(png, folder, kind='image', current=current)
