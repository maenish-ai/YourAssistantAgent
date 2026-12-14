from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from yaa_lite.ui.reminder_request import Reminders, handle_reminder, reminder_request


@pytest.mark.parametrize('text, seconds, label', [
    ('ذكّرني بعد ٢٠ دقيقة بشرب الماء', 1200, 'بشرب الماء'),
    ('ذكرني بعد ساعة بالاتصال', 3600, 'بالاتصال'),
    ('ذَكِّرْني بعد ٣ أيام بِمَوعدي', 259200, 'بِمَوعدي'),
    ('Please REMIND ME IN 2 hours TO Call Ali', 7200, 'Call Ali'),
    ('Remind me in 1 day to Check', 86400, 'Check'),
])
def test_literal(text, seconds, label):
    assert reminder_request(text) == (seconds, label)


@pytest.mark.parametrize('suffix', ['0 minutes to call', '366 days to call', '2 hours and 5 minutes to call',
                                    '1 minute to', '1 minute to a\nb', '1 hour to \u202ecall',
                                    '1 day to ' + 'a' * 301, '1.5 hours to call'])
def test_invalid(suffix):
    with pytest.raises(ValueError):
        reminder_request('Remind me in ' + suffix)


def test_boundaries():
    assert reminder_request('Can you remind me in 5 minutes?') is None
    assert reminder_request('ذكرني باسم المدينة') is None
    with pytest.raises(ValueError):
        reminder_request('ذكرني بعد ساعة و ٢٠ دقيقة بالموعد')


@pytest.mark.parametrize('case', ['cancel', 'busy', 'session', 'memory', 'attachment', 'edit', 'composer', 'mic', 'reenter'])
def test_confirmation(goal_bound_context, monkeypatch, case):
    db, _, _, ctx = goal_bound_context
    raw = 'Remind me in 5 minutes to Read'
    chat = SimpleNamespace(db=db, session_id=ctx['session_id'], status=Mock(), input=Mock(),
                           t=lambda ar, en: en, winfo_exists=lambda: True, winfo_manager=lambda: 'pack')
    chat.input.get.return_value = raw

    def confirm(title, message, **kw):
        assert 'Read' in message and 'backups' in message and kw['default'] == 'no'
        if case == 'session':
            chat.session_id = None
        if case == 'memory':
            db.update_session(chat.session_id, memory_enabled=False)
        if case == 'attachment':
            chat.attachments = ['local']
        if case == 'mic':
            chat._v300_mic_active = True
        if case == 'composer':
            chat.input = Mock()
            chat.input.get.return_value = raw
        if case == 'edit':
            chat.input.get.return_value = 'changed'
        if case == 'reenter':
            assert handle_reminder(chat, raw)
        return case != 'cancel'

    dialog = Mock(side_effect=confirm)
    monkeypatch.setattr('tkinter.messagebox.askyesno', dialog)
    chat.busy = case == 'busy'
    assert handle_reminder(chat, raw)
    assert dialog.call_count == int(not chat.busy)
    assert len(Reminders(db).poll(details=True)) == int(case == 'reenter')
    assert chat.input.delete.called == (case == 'reenter')
    assert not chat._confirming_reminder


@pytest.mark.parametrize('raw', [
    'ذكّرني بعد ساعة ٣٠ دقيقة بالاتصال', 'ذكّرني بعد ساعة وثلث بالاتصال',
    'ذكرني بعد ساعة إلا ربع بالاتصال', 'ذكّرني بعد ساعة و  نصف بالاتصال',
    'ذكّرني بعد ساعة and 20 minutes بالاتصال', 'ذكّرني بعد ساعة، و١٠ دقائق بالاتصال',
    'ذكرني بعد ١ hour بالاتصال', 'Remind me in 1 ساعة to call',
    'Remind me in 2 mİnutes to call', 'Remind me in5 minutes to call',
    'Remind me in 1 hour to 30 minutes to call', 'Remind me\u200e in 1 hour to call',
])
def test_malformed_or_compound_stays_local(raw):
    chat = SimpleNamespace(status=Mock(), t=lambda ar, en: en)
    assert handle_reminder(chat, raw)
    chat.status.configure.assert_called_once()


def test_fully_vocalized_command():
    assert reminder_request('ذَكِّرْنِي بعد ١٠ دقائق بشراء ٢ لتر ماء') == (600, 'بشراء ٢ لتر ماء')
