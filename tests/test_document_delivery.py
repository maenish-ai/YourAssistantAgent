from hashlib import sha256
from io import BytesIO
from types import SimpleNamespace
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pytest

from yaa_lite.capabilities.document import document_bytes, save_document


TEXT = '  العربية\t123\r\n\nEnglish 🌍 <w:fldSimple/> &  '


def test_plain_document_structure():
    with ZipFile(BytesIO(document_bytes(TEXT))) as archive:
        assert archive.testzip() is None
        assert sorted(archive.namelist()) == ['[Content_Types].xml', '_rels/.rels', 'word/document.xml']
        assert b'External' not in archive.read('_rels/.rels')
        root = ET.fromstring(archive.read('word/document.xml'))
    first, empty, last = root.findall('.//{*}p')
    assert first.find('{*}pPr/{*}bidi') is not None
    assert last.find('{*}pPr/{*}bidi') is None
    assert first.find('{*}r/{*}tab') is not None
    assert [t.text for t in first.iterfind('.//{*}t')] == ['  العربية', '123']
    assert not ''.join(empty.itertext())
    assert ''.join(last.itertext()) == TEXT.split('\n')[-1]
    assert root.find('.//{*}fldSimple') is None


@pytest.mark.parametrize('text', [None, '', '  ', 'a\0', 'a\uffff', '\ud800', 'a' * 20001])
def test_invalid_document(text):
    with pytest.raises(ValueError):
        document_bytes(text)


def test_document_revoked_during_delivery(tmp_path):
    checks = iter([True, False])
    with pytest.raises(ValueError):
        save_document(TEXT, tmp_path, current=lambda: next(checks))
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize('action', ['cancel', 'switch', 'lock', 'private', 'save', 'reunlock'])
def test_local_conversion(tmp_path, monkeypatch, action):
    import tkinter as tk
    from yaa_lite.ui.document import DocumentDialog

    try:
        chat = tk.Tk()
    except tk.TclError:
        pytest.skip('Tk display unavailable')
    security = SimpleNamespace(unlocked=True, unlock_generation=1)
    session = dict(is_private=False, memory_enabled=True)
    chat.session_id = 1
    chat.db = SimpleNamespace(_memory_security=security, get_session=lambda sid: session)
    chat.t = lambda ar, en: en
    chat._v300_last_assistant_reply = 'never import'
    try:
        dialog = DocumentDialog(chat)
        assert not dialog.content.get('1.0', 'end-1c')
        dialog.content.insert('1.0', TEXT)

        def choose(**kwargs):
            if action == 'cancel':
                return ''
            if action == 'switch':
                chat.session_id += 1
            if action == 'lock':
                security.unlocked = False
            if action == 'private':
                session['is_private'] = True
            if action == 'reunlock':
                security.unlock_generation += 1
            return str(tmp_path)

        monkeypatch.setattr('tkinter.filedialog.askdirectory', choose)
        dialog.save.invoke()
        if action == 'save':
            saved, = tmp_path.iterdir()
            assert saved.suffix == '.docx'
            assert sha256(saved.read_bytes()).hexdigest() in dialog.status.cget('text')
            with ZipFile(saved) as package:
                assert b'never import' not in package.read('word/document.xml')
        else:
            assert not list(tmp_path.iterdir())
            assert bool(dialog.winfo_exists()) == (action == 'cancel')
    finally:
        chat.destroy()
