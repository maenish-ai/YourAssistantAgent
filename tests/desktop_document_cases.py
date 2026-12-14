"""Desktop setup installs process-wide patches. Run in a separate interpreter."""
from types import SimpleNamespace
from zipfile import ZipFile

import pytest

from yaa_lite.ui.document import DocumentDialog


@pytest.mark.parametrize('case', ['save', 'retry', 'cancel', 'attachment', 'private', 'busy', 'oversize',
                                  'reminder', 'reminder_cancel', 'reminder_switch', 'reminder_unlock'])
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
            pytest.fail('Local commands must bypass upload, model and message storage')

        chat = ChatWindow(root, settings, sid, FacebookService(db, settings), SimpleNamespace(native_turn=forbidden))
        chat.pack()
        monkeypatch.setattr(db, 'add_message', forbidden)
        monkeypatch.setattr('yaa_lite.github_upload_v430.is_upload_request', forbidden)
        if case.startswith('reminder'):
            from unittest.mock import Mock
            from yaa_lite.storage.reminders import Reminders

            raw = 'ذكّرني بعد ٢٠ دقيقة Upload ZIP to GitHub'

            def confirm(title, message, **options):
                assert options['parent'] is chat and options['default'] == 'no'
                assert 'Upload ZIP to GitHub' in message
                assert Reminders(db).poll(details=True) == []
                if case == 'reminder_switch':
                    chat.session_id = db.create_session('second session')
                if case == 'reminder_unlock':
                    db._memory_security.unlock_with_password('synthetic goal store password')
                return case != 'reminder_cancel'

            dialog = Mock(side_effect=confirm)
            monkeypatch.setattr('tkinter.messagebox.askyesno', dialog)
            chat.input.insert('1.0', raw)
            chat.send()
            dialog.assert_called_once()
            rows = Reminders(db).poll(details=True)
            if case != 'reminder':
                assert rows == []
                assert chat.input.get('1.0', 'end-1c') == raw
                return
            row, = rows
            assert row['body'] == 'Upload ZIP to GitHub' and row['budget'] == 1
            assert row['mode'] == 'reminder' and row['period'] == 0
            assert not chat.input.get('1.0', 'end-1c')
            return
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
