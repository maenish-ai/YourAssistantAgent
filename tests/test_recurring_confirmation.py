"""Recurring chat commands through the actual encrypted reminder database."""
from contextlib import closing
from datetime import datetime, timedelta
import time
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from yaa_lite.storage.db import ChatDB
from yaa_lite.storage.encrypted_sqlite import is_encrypted_database
from yaa_lite.storage.reminders import Reminders
from yaa_lite.ui.reminder_request import handle_reminder


DAY = 86400
DAILY = 'Remind me every day for 3 days to Read'
WEEKLY = 'ذكرني كل أسبوع لمدة ٤ أسابيع بالاتصال'


@pytest.fixture
def chat(goal_bound_context):
    db, _, _, ctx = goal_bound_context
    return SimpleNamespace(db=db, session_id=ctx['session_id'], status=Mock(), input=Mock(),
                           t=lambda ar, en: en, winfo_exists=lambda: True, winfo_manager=lambda: 'pack')


@pytest.mark.parametrize('raw,label,period,budget', [
    (DAILY, 'Read', DAY, 3),
    (WEEKLY, 'بالاتصال', 7 * DAY, 4),
])
def test_confirm_reopen_and_exhaust(chat, monkeypatch, raw, label, period, budget):
    chat.input.get.return_value = raw
    if raw == WEEKLY:
        chat.t = lambda ar, en: ar
    dialog = Mock(return_value=True)
    monkeypatch.setattr('tkinter.messagebox.askyesno', dialog)
    before = int(time.time())
    assert handle_reminder(chat, raw)
    after = int(time.time())
    dialog.assert_called_once()
    assert dialog.call_args.kwargs['default'] == 'no'
    preview = dialog.call_args.args[1]
    assert label in preview
    chat.input.delete.assert_called_once_with('1.0', 'end')
    chat.input.edit_reset.assert_called_once()

    path, security = chat.db.path, chat.db._memory_security
    chat.db.close()
    assert is_encrypted_database(path)
    if len(label.encode()) >= 12:
        assert label.encode() not in path.read_bytes()
    with closing(ChatDB(path, memory_security=security)) as reopened:
        now = after
        store = Reminders(reopened, lambda: now)
        row, = store.poll(details=True)
        assert (row['body'], row['period'], row['budget']) == (label, period, budget)
        assert row['mode'] == 'reminder' and row['pending'] is None
        first = row['first_at']
        assert before + period <= first <= after + period
        start = datetime.fromtimestamp(first).astimezone()
        last = start + timedelta(seconds=period * (budget - 1))
        assert start.isoformat(sep=' ') in preview
        assert last.isoformat(sep=' ') in preview
        assert f'{budget} تذكيرات' in preview if raw == WEEKLY else f'{budget} reminders' in preview
        interval = '168 ساعة' if raw == WEEKLY else '24 hours'
        assert interval in preview
        for occurrence in range(budget):
            now = first + occurrence * period - 1
            assert store.poll() == 0
            now += 1
            assert store.poll() == 1
            pending, = store.poll(details=True)
            assert pending['pending'] == now and pending['consumed'] == occurrence + 1
            assert store.acknowledge(row['id'], now)
            assert store.poll() == 0
        now += period
        assert store.poll() == 0
        assert store.poll(details=True)[0]['consumed'] == budget


@pytest.mark.parametrize('raw', [DAILY, WEEKLY])
@pytest.mark.parametrize('switch', [False, True])
def test_cancel_or_session_switch_preserves_draft(chat, monkeypatch, raw, switch):
    chat.input.get.return_value = raw

    def confirm(*args, **kwargs):
        assert Reminders(chat.db).poll(details=True) == []
        if switch:
            chat.session_id = chat.db.create_session('hammer')
        return switch

    dialog = Mock(side_effect=confirm)
    monkeypatch.setattr('tkinter.messagebox.askyesno', dialog)
    assert handle_reminder(chat, raw)
    dialog.assert_called_once()
    chat.input.delete.assert_not_called()
    chat.input.edit_reset.assert_not_called()
    assert Reminders(chat.db).poll(details=True) == []


@pytest.mark.parametrize('raw', [
    'Remind me every day for 0 days to Read',
    'Remind me every day for 366 days to Read',
    'Remind me every day for 3 days to',
    'ذكرني كل أسبوع لمدة ٠ أسابيع بالاتصال',
    'ذكرني كل أسبوع لمدة ٤ أسابيع',
])
def test_invalid_recurrence_stays_local(chat, monkeypatch, raw):
    chat.input.get.return_value = raw
    dialog = Mock(return_value=False)
    monkeypatch.setattr('tkinter.messagebox.askyesno', dialog)
    assert handle_reminder(chat, raw)
    dialog.assert_not_called()
    chat.status.configure.assert_called_once()
    chat.input.delete.assert_not_called()
    assert Reminders(chat.db).poll(details=True) == []


@pytest.mark.parametrize('days', [0, 3])
def test_send_routes_recurrence_before_publish_or_chat(chat, monkeypatch, days):
    from yaa_lite import github_upload_v430
    from yaa_lite.ui import chat_window

    class Window:
        _build = Mock()
        send = Mock(side_effect=AssertionError('Forwarded local reminder to chat'))

    monkeypatch.setattr(chat_window, 'ChatWindow', Window)
    monkeypatch.setattr(github_upload_v430, 'is_upload_request',
                        Mock(side_effect=AssertionError('Forwarded reminder to upload')))
    github_upload_v430.apply_v430_ui()
    raw = f'Remind me every day for {days} days to Upload ZIP to GitHub'
    chat.input.get.return_value = raw
    dialog = Mock(return_value=True)
    monkeypatch.setattr('tkinter.messagebox.askyesno', dialog)
    Window.send(chat)
    rows = Reminders(chat.db).poll(details=True)
    if days:
        dialog.assert_called_once()
        assert len(rows) == 1 and rows[0]['body'] == 'Upload ZIP to GitHub'
    else:
        dialog.assert_not_called()
        assert not rows
