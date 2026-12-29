import io
import subprocess
from pathlib import Path

import pytest
from PIL import Image, PngImagePlugin

from yaa_lite.vision import local_ocr


def _png(size=(16, 16)):
    metadata = PngImagePlugin.PngInfo()
    metadata.add_text("Private", "must not reach engine")
    encoded = io.BytesIO()
    Image.new("RGB", size, "white").save(encoded, format="PNG", pnginfo=metadata)
    return encoded.getvalue()


def test_ocr_uses_in_memory_stdin_without_metadata_or_shell(monkeypatch):
    monkeypatch.setattr(local_ocr, "_engine", lambda: Path("/trusted/tesseract"))

    def run(args, **kwargs):
        assert args == [str(Path("/trusted/tesseract")), "stdin", "stdout", "-l", "ara+eng"]
        assert kwargs["timeout"] == 10
        assert "shell" not in kwargs
        assert b"must not reach engine" not in kwargs["input"]
        with Image.open(io.BytesIO(kwargs["input"])) as image:
            assert image.size == (16, 16)
        return subprocess.CompletedProcess(args, 0, stdout="اختبار\x1b\n".encode())

    monkeypatch.setattr(subprocess, "run", run)
    assert local_ocr.recognize_image(_png(), language="ara+eng") == "اختبار"


@pytest.mark.parametrize("image_bytes", [b"not an image", b""])
def test_invalid_file_does_not_launch_engine(monkeypatch, image_bytes):
    monkeypatch.setattr(local_ocr, "_engine", lambda: pytest.fail("launched OCR"))
    with pytest.raises(local_ocr.OCRError):
        local_ocr.recognize_image(image_bytes)


def test_pixel_limit_checked_before_engine(monkeypatch):
    monkeypatch.setattr(local_ocr, "MAX_PIXELS", 10)
    monkeypatch.setattr(local_ocr, "_engine", lambda: pytest.fail("launched OCR"))
    with pytest.raises(local_ocr.OCRError, match="8 megapixels"):
        local_ocr.recognize_image(_png())


def test_timeout_uses_safe_message(monkeypatch):
    monkeypatch.setattr(local_ocr, "_engine", lambda: Path("/trusted/tesseract"))

    def run(*args, **kwargs):
        raise subprocess.TimeoutExpired("tesseract", 10)

    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(local_ocr.OCRError, match="timed out"):
        local_ocr.recognize_image(_png())


def test_selected_region_excludes_surrounding_pixels_from_engine(monkeypatch):
    monkeypatch.setattr(local_ocr, "_engine", lambda: Path("/trusted/tesseract"))
    source = io.BytesIO()
    with Image.new("RGB", (8, 8), "red") as image:
        image.paste("white", (2, 1, 6, 7))
        image.save(source, format="PNG")

    def run(args, **kwargs):
        with Image.open(io.BytesIO(kwargs["input"])) as image:
            assert image.size == (4, 6)
            assert image.getextrema() == ((255, 255),) * 3
        return subprocess.CompletedProcess(args, 0, stdout=b"cropped")

    monkeypatch.setattr(local_ocr.subprocess, "run", run)
    assert local_ocr.recognize_image(source.getvalue(), region=(2, 1, 6, 7)) == "cropped"


@pytest.mark.parametrize("region", [(-1, 0, 10, 10), (1, 1, 1, 3), (3, 8, 4, 7), (0, 0, 17, 16)])
def test_invalid_region_never_launches_engine(monkeypatch, region):
    monkeypatch.setattr(local_ocr, "_engine", lambda: pytest.fail("launched OCR"))
    with pytest.raises(local_ocr.OCRError, match="selected region"):
        local_ocr.recognize_image(_png(), region=region)


@pytest.mark.parametrize("mode", ["RGBA", "P"])
def test_normalized_ocr_excludes_hidden_pixels_and_color_profile(monkeypatch, mode):
    source = io.BytesIO()
    with Image.new(mode, (2, 1)) as image:
        options = {"icc_profile": b"private profile payload"}
        if mode == "RGBA":
            image.putdata([(0, 0, 0, 0), (15, 30, 45, 255)])
        else:
            image.putpalette([0, 0, 0, 15, 30, 45] + [0] * 762)
            image.putdata([0, 1])
            options["transparency"] = 0
        image.save(source, format="PNG", **options)
    monkeypatch.setattr(local_ocr, "_engine", lambda: Path("/trusted/tesseract"))

    def run(args, **kwargs):
        with Image.open(io.BytesIO(kwargs["input"])) as image:
            assert image.mode == "RGB"
            assert list(image.get_flattened_data()) == [(255, 255, 255), (15, 30, 45)]
            assert "icc_profile" not in image.info
        return subprocess.CompletedProcess(args, 0, stdout=b"visible")

    monkeypatch.setattr(local_ocr.subprocess, "run", run)
    assert local_ocr.recognize_image(source.getvalue()) == "visible"


def test_ocr_rejects_tiff_before_invoking_engine(monkeypatch):
    encoded = io.BytesIO()
    with Image.new("RGB", (4, 4), "white") as image:
        image.save(encoded, format="TIFF")
    monkeypatch.setattr(local_ocr, "_engine", lambda: pytest.fail("launched OCR"))
    with pytest.raises(local_ocr.OCRError, match="PNG or JPEG"):
        local_ocr.recognize_image(encoded.getvalue())
