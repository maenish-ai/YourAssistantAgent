from hashlib import sha256
from io import BytesIO
from struct import pack
import zlib

import pytest
from PIL import Image, PngImagePlugin

from yaa_lite.capabilities.image_delivery import deliver_image
from yaa_lite.capabilities.routing import Route

ROUTE = Route('synthetic', 3, ())
SIZE = (64, 48)


def png(mode='RGB'):
    out = BytesIO()
    info = PngImagePlugin.PngInfo()
    info.add_text('prompt', 'private-input', zip=True)
    Image.new(mode, SIZE, 'green').save(out, format='PNG', pnginfo=info)
    return out.getvalue()


def chunk(kind, payload):
    return pack('>I', len(payload)) + kind + payload + pack('>I', zlib.crc32(kind + payload))


@pytest.mark.parametrize('mode', ['RGB', 'RGBA'])
def test_only_reviewed_pixels_saved(tmp_path, mode):
    data = png(mode)
    seen = []
    path = deliver_image(ROUTE, data, SIZE, current=lambda: True,
                         review=lambda item: seen.append(item) or tmp_path)
    item, = seen
    assert path.suffix == '.png' and path.read_bytes() == item.png
    assert item.source_digest == sha256(data).hexdigest()
    assert item.output_digest == sha256(item.png).hexdigest()
    assert item.provider_id == 'synthetic' and item.remaining_units == 3
    with Image.open(path) as saved, Image.open(BytesIO(data)) as original:
        assert not saved.info and saved.mode == mode
        assert saved.tobytes() == original.tobytes()


@pytest.mark.parametrize('data', [
    b'', b'<html>', png('L'), png()[:-1], png() + b'x', png()[:-1] + b'x',
    png()[:33] + chunk(b'acTL', pack('>II', 1, 0)) + png()[33:],
    png()[:33] + chunk(b'IDAT', zlib.compress(bytes(900000))) + png()[-12:],
    png()[:33] + chunk(b'IDAT', b'bad') + png()[-12:],
    png()[:33] + chunk(b'IDAT', zlib.compress(b'x')) + png()[-12:],
])
def test_invalid_output_not_previewed(data):
    with pytest.raises(ValueError):
        deliver_image(ROUTE, data, SIZE, current=lambda: True, review=lambda _: pytest.fail())


@pytest.mark.parametrize('size', [(10, 10), (2049, 48), (True, 48), (0, 0)])
def test_wrong_dimensions(size):
    with pytest.raises(ValueError):
        deliver_image(ROUTE, png(), size, current=lambda: True, review=lambda _: pytest.fail())


@pytest.mark.parametrize('stage', range(5))
def test_revoked(tmp_path, stage):
    checks = iter([True] * stage + [False])
    try:
        result = deliver_image(ROUTE, png(), SIZE, current=lambda: next(checks), review=lambda _: tmp_path)
        assert result is None
    except ValueError:
        assert stage >= 3
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize('action', ['approve', 'reject', 'revoke', 'cancel'])
def test_desktop_review(monkeypatch, tmp_path, action):
    import tkinter as tk
    from tkinter import ttk
    from yaa_lite.ui.image_delivery import review_image

    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip('Tk display unavailable')
    root.t = lambda ar, en: en
    active = True

    def choose(**kwargs):
        nonlocal active
        active = action != 'revoke'
        return '' if action == 'cancel' else str(tmp_path)

    def click():
        window, = root.winfo_children()
        buttons = [w for w in window.winfo_children() if isinstance(w, ttk.Button)]
        buttons[0 if action == 'reject' else 1].invoke()

    monkeypatch.setattr('tkinter.filedialog.askdirectory', choose)
    try:
        root.after(50, click)
        root.after(3000, lambda: [w.destroy() for w in root.winfo_children()])
        path = review_image(root, ROUTE, png(), SIZE, current=lambda: active)
        if action == 'approve':
            assert path.is_file()
        else:
            assert path is None and not list(tmp_path.iterdir())
    finally:
        root.destroy()
