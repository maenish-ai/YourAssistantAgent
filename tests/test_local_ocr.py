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
        assert args == ["/trusted/tesseract", "stdin", "stdout", "-l", "ara+eng"]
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
