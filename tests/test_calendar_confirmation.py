"""Local calendar requests through the desktop Send handler and encrypted store."""
from datetime import date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from yaa_lite import github_upload_v430
from yaa_lite.storage.reminders import Reminders
from yaa_lite.ui import chat_window, reminder_request


@pytest.fixture
def chat(goal_bound_context, monkeypatch):
    db, _, _, ctx = goal_bound_context

    class Window:
        _build = Mock()
        send = Mock(side_effect=AssertionError('Forwarded calendar request to ordinary chat'))

    monkeypatch.setattr(chat_window, 'ChatWindow', Window)
    monkeypatch.setattr(github_upload_v430, 'is_upload_request',
                        Mock(side_effect=AssertionError('Forwarded reminder to upload')))
    github_upload_v430.apply_v430_ui()
    obj = SimpleNamespace(db=db, session_id=ctx['session_id'], status=Mock(), input=Mock(),
                          t=lambda ar, en: en, winfo_exists=lambda: True, winfo_manager=lambda: 'pack')
    obj.send = lambda: Window.send(obj)
    obj.dialog = Mock(return_value=True)
    monkeypatch.setattr('tkinter.messagebox.askyesno', obj.dialog)
    return obj


@pytest.mark.parametrize('template,label', [
    ('Remind me tomorrow at 14:30 to Upload ZIP to GitHub', 'Upload ZIP to GitHub'),
    ('ذكّرني غدًا الساعة ١٤:٣٠ بالاتصال', 'بالاتصال'),
    ('Remind me on {day} at 14:30 to Read', 'Read'),
])
def test_confirm_calendar_once(chat, template, label):
    day = date.today() + timedelta(days=1)
    due = datetime.combine(day, datetime.min.time()).replace(hour=14, minute=30).astimezone()
    chat.input.get.return_value = template.format(day=day)
    chat.send()
    chat.dialog.assert_called_once()
    assert chat.dialog.call_args.kwargs['default'] == 'no'
    preview = chat.dialog.call_args.args[1]
    assert due.isoformat(sep=' ') in preview and label in preview
    chat.input.delete.assert_called_once()
    now = int(due.timestamp()) - 1
    store = Reminders(chat.db, lambda: now)
    row, = store.poll(details=True)
    assert (row['period'], row['budget'], row['body'], row['first_at']) == (0, 1, label, now + 1)
    assert row['offset_minutes'] == due.utcoffset().total_seconds() / 60
    assert store.poll() == 0
    now += 1
    assert store.poll() == 1
    assert store.acknowledge(row['id'], now)
    assert store.poll() == 0


@pytest.mark.parametrize('case', ['cancel', 'edit', 'changed_due', 'expired'])
def test_confirmation_becomes_stale(chat, monkeypatch, case):
    chat.input.get.return_value = 'Remind me tomorrow at 14:30 to Read'

    def decide(*args, **kwargs):
        if case == 'changed_due':
            later = datetime.now().astimezone() + timedelta(days=2)
            monkeypatch.setattr(reminder_request, 'resolve_due', Mock(return_value=later))
        elif case == 'expired':
            monkeypatch.setattr(reminder_request, 'resolve_due', Mock(side_effect=ValueError))
        elif case == 'edit':
            chat.input.get.return_value = 'New draft'
        return case != 'cancel'

    chat.dialog.side_effect = decide
    chat.send()
    chat.dialog.assert_called_once()
    chat.input.delete.assert_not_called()
    assert Reminders(chat.db).poll(details=True) == []


@pytest.mark.parametrize('raw', [
    'Remind me on 2001-01-01 at 09:30 to Call',
    'ذكّرني غدًا الساعة ٢٥:٠٠ بالاتصال',
    'Remind me tomorrow at 14:30',
])
def test_bad_calendar_request_stays_local(chat, raw):
    chat.input.get.return_value = raw
    chat.send()
    chat.dialog.assert_not_called()
    chat.input.delete.assert_not_called()
    chat.status.configure.assert_called_once()
