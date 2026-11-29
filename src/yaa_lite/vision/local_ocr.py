"""Opt-in OCR for an explicitly selected local PNG or JPEG."""
from __future__ import annotations

import argparse
import io
import os
from pathlib import Path
import subprocess
import unicodedata

from PIL import Image

MAX_IMAGE_BYTES = 16 * 1024 * 1024
MAX_PIXELS = 8_000_000
MAX_TEXT = 4_000
LANGUAGES = ("eng", "ara", "ara+eng")


class OCRError(RuntimeError):
    pass


def _engine() -> Path:
    filename = "tesseract.exe" if os.name == "nt" else "tesseract"
    for directory in os.environ.get("PATH", "").split(os.pathsep):
        folder = Path(directory.strip('"'))
        candidate = folder / filename
        if folder.is_absolute() and candidate.is_file() and os.access(candidate, os.X_OK):
            return candidate
    raise OCRError("Install Tesseract OCR and add its installation folder to PATH.")


def _normalize_image(image_bytes: bytes, region: tuple[int, int, int, int] | None) -> bytes:
    if not 0 < len(image_bytes) <= MAX_IMAGE_BYTES:
        raise OCRError("Choose an image no larger than 16 MiB.")
    try:
        with Image.open(io.BytesIO(image_bytes), formats=("PNG", "JPEG")) as image:
            if image.width * image.height > MAX_PIXELS:
                raise OCRError("Choose an image no larger than 8 megapixels.")
            if getattr(image, "n_frames", 1) != 1:
                raise OCRError("Choose a still image.")
            if region is not None:
                if len(region) != 4 or any(type(value) is not int for value in region):
                    raise OCRError("Choose four integer pixel coordinates for the region.")
                left, top, right, bottom = region
                if not (0 <= left < right <= image.width and 0 <= top < bottom <= image.height):
                    raise OCRError("The selected region must be inside the image and have a positive area.")
            selected = image if region is None else image.crop(region)
            with Image.new("RGB", selected.size, "white") as pixels, io.BytesIO() as normalized:
                # Composite visible pixels onto the OCR backdrop. Straight RGB
                # conversion exposes values hidden under transparent pixels.
                if "A" in selected.getbands() or "transparency" in selected.info:
                    with selected.convert("RGBA") as visible, visible.getchannel("A") as alpha:
                        pixels.paste(visible, mask=alpha)
                else:
                    pixels.paste(selected)
                pixels.save(normalized, format="PNG")
                return normalized.getvalue()
    except (OSError, ValueError, Image.DecompressionBombError) as error:
        raise OCRError("Could not read the selected PNG or JPEG.") from error


def recognize_image(
    image_bytes: bytes, *, language: str = "eng", region: tuple[int, int, int, int] | None = None,
) -> str:
    """Return bounded, untrusted text without saving the image or transcript."""
    if language not in LANGUAGES:
        raise OCRError("Choose eng, ara, or ara+eng.")
    png = _normalize_image(image_bytes, region)
    engine = _engine()
    try:
        result = subprocess.run(
            [str(engine), "stdin", "stdout", "-l", language],
            input=png, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=10,
            check=True,
        )
    except subprocess.TimeoutExpired as error:
        raise OCRError("OCR timed out. Try a smaller image.") from error
    except (OSError, subprocess.CalledProcessError) as error:
        raise OCRError("Tesseract failed. Check that the requested language pack is installed.") from error
    decoded = result.stdout.decode("utf-8", errors="replace")
    text = "".join(char for char in decoded if char in "\n\t" or not unicodedata.category(char).startswith("C")).strip()
    return text if len(text) <= MAX_TEXT else text[:MAX_TEXT] + "\n[OCR output truncated]"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path, help="Owner-selected PNG or JPEG")
    parser.add_argument("--language", choices=LANGUAGES, default="eng")
    parser.add_argument(
        "--region", nargs=4, type=int, metavar=("LEFT", "TOP", "RIGHT", "BOTTOM"),
        help="Read only this rectangle in source-image pixels. Right and bottom are exclusive.",
    )
    args = parser.parse_args()
    try:
        if not args.image.is_file():
            raise OCRError("Choose a regular image file.")
        with args.image.open("rb") as source:
            text = recognize_image(
                source.read(MAX_IMAGE_BYTES + 1), language=args.language,
                region=tuple(args.region) if args.region is not None else None,
            )
    except (OCRError, OSError) as error:
        parser.exit(1, f"OCR failed: {error}\n")
    print(text or "No text was recognized.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
