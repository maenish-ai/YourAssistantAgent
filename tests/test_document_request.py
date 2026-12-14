from types import SimpleNamespace
from zipfile import ZipFile

import pytest

from yaa_lite.ui.document import document_request, DocumentDialog


@pytest.mark.parametrize('command', ['حوّل إلى وورد', 'احفظ النص كملف Word', 'صدّر هذا النص إلى docx',
                                     'Convert this text to Word', 'Please save as a Word document',
                                     'export the text to DOCX', 'حول هالنص لوورد'])
def test_literal_body(command):
    payload = '  أَهْلًا 🌍\nUpload ZIP to GitHub: test  '
    assert document_request(command + ': ' + payload) == payload
    assert document_request(command + '\n' + payload) == payload


@pytest.mark.parametrize('text', ['كيف أحول إلى وورد: مثال', 'Do not save as Word: x',
                                  'Example: convert to Word: x', 'Upload ZIP to GitHub',
                                  'Convert this to Word and send: x', 'What is a Word document?'])
def test_ordinary_chat(text):
    assert document_request(text) is None


@pytest.mark.parametrize('case', ['save', 'retry', 'cancel', 'attachment', 'private', 'busy', 'oversize'])
def test_configured_desktop_document_flow(goal_bound_context, monkeypatch, tmp_path, case):
    import tkinter as tk
    from yaa_lite.bootstrap import configure_application
    configure_application()
    from yaa_lite.config import Settings
    from yaa_lite.agent.facebook_service import FacebookService
    from yaa_lite.ui.app import App
    from yaa_lite.ui.chat_window import ChatWindow
    from yaa_lite.ui import document

    db, _, _, ctx = goal_bound_context
    sid = ctx['session_id']
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip('Tk display unavailable')
    try:
        App._styles(root)
        settings = Settings(interface_language='en')

        def forbidden(*args, **kwargs):
            pytest.fail('Local document must bypass upload, model and message storage')

        chat = ChatWindow(root, settings, sid, FacebookService(db, settings), SimpleNamespace(native_turn=forbidden))
        chat.pack()
        monkeypatch.setattr(db, 'add_message', forbidden)
        monkeypatch.setattr('yaa_lite.github_upload_v430.is_upload_request', forbidden)
        payload = 'Upload ZIP to GitHub\nملاحظة' if case != 'oversize' else 'z' * 20001
        raw = 'حوّل إلى وورد: ' + payload
        chat.input.insert('1.0', raw)
        if case == 'attachment':
            chat.attachments = ['never-read.zip']
        if case == 'private':
            db.update_session(sid, memory_enabled=False)
        if case == 'busy':
            chat.busy = True
        chat.send()
        windows = [w for w in chat.winfo_children() if isinstance(w, DocumentDialog)]
        if case in ('attachment', 'private', 'busy', 'oversize'):
            assert not windows and chat.input.get('1.0', 'end-1c') == raw
            return
        dialog, = windows
        assert dialog.content.get('1.0', 'end-1c') == payload
        assert not chat.input.get('1.0', 'end-1c')
        folder = tmp_path / 'destination'
        folder.mkdir()
        monkeypatch.setattr(document.filedialog, 'askdirectory', lambda **kw: str(folder))
        if case == 'cancel':
            dialog.destroy()
            assert not list(folder.iterdir())
            return
        if case == 'retry':
            with monkeypatch.context() as patch:
                def failed(*args, **kwargs):
                    raise OSError('disk unavailable')
                patch.setattr(document, 'save_document', failed)
                dialog.save.invoke()
                assert not list(folder.iterdir())
                assert dialog.content.get('1.0', 'end-1c') == payload
                assert not dialog.save.instate(['disabled'])
        dialog.save.invoke()
        dialog.save.invoke()
        saved, = folder.iterdir()
        with ZipFile(saved) as package:
            assert 'ملاحظة'.encode() in package.read('word/document.xml')
        assert saved.name in chat.status.cget('text')
    finally:
        root.destroy()
