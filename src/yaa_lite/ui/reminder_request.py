"""Explicit relative reminders. Never interpret the label as another command."""
from datetime import datetime
import re
import time
import unicodedata
from tkinter import TclError, messagebox

from .reminders import Reminders, _ERRORS

_PREFIX = re.compile(r'(?:(?:please\s+)?remind\s+me\s+in|ذ[\u064b-\u0652]*ك[\u064b-\u0652]*ر[\u064b-\u0652]*ني\s+بعد)\b', re.I)
_UNITS = {'minute': 60, 'minutes': 60, 'دقيقة': 60, 'دقائق': 60,
          'hour': 3600, 'hours': 3600, 'ساعة': 3600, 'ساعات': 3600,
          'day': 86400, 'days': 86400, 'يوم': 86400, 'أيام': 86400, 'ايام': 86400}
_DELAY = re.compile(r' +(?:(\d{1,6}) +)?(' + '|'.join(_UNITS) + r') +(.+)', re.I)


def reminder_request(raw):
    """Return None for ordinary chat and raise for invalid explicit requests."""
    text = raw.strip()
    prefix = _PREFIX.match(text)
    if not prefix:
        return None
    if len(raw) > 400 or any(unicodedata.category(c) in ('Cc', 'Cf', 'Zl', 'Zp') for c in raw):
        raise ValueError
    match = _DELAY.fullmatch(text, prefix.end())
    if not match:
        raise ValueError
    count, unit, label = match.groups()
    if count is None and unit not in ('دقيقة', 'ساعة', 'يوم'):
        raise ValueError
    delay = int(count or 1) * _UNITS[unit.lower()]
    if prefix.group().isascii():
        if not re.match('to +', label, re.I):
            raise ValueError
        label = label[3:].strip()
    if (not 0 < delay <= 365 * 86400 or not 1 <= len(label) <= 300
            or re.match(r'(?:و *\d|ونصف|و نصف|و *ربع|و *دقيق|و *ساع|و *يوم)', label)):
        raise ValueError
    return delay, label


def handle_reminder(chat, raw):
    if getattr(chat, '_confirming_reminder', False):
        return True
    try:
        request = reminder_request(raw)
    except ValueError:
        chat.status.configure(text=chat.t('مثال «ذكّرني بعد ٢٠ دقيقة بشرب الماء»',
                                          'Try “Remind me in 20 minutes to drink water”'))
        return True
    if request is None:
        return False
    delay, label = request
    sid = chat.session_id
    store = Reminders(chat.db)

    def current():
        if (not chat.winfo_exists() or not chat.winfo_manager() or chat.session_id != sid
                or chat.db is not store.db or not store.active() or getattr(chat, 'busy', False)
                or getattr(chat, 'attachments', None) or getattr(chat, '_v300_branch_cancel', None) is not None
                or chat.input.get('1.0', 'end-1c') != raw):
            return False
        session = store.db.get_session(sid)
        return session and not session.get('is_private') and session.get('memory_enabled')

    chat._confirming_reminder = True
    try:
        if not current():
            raise ValueError
        due = datetime.fromtimestamp(int(time.time()) + delay).astimezone()
        stamp = due.isoformat(sep=' ')
        notice = chat.t(
            'حفظ تذكير واحد في الملف الشخصي ونسخه الاحتياطية؟ يظهر داخل التطبيق المفتوح بعد فك القفل '
            'لمدة ٢٤ ساعة من الموعد دون تنفيذ أي أمر.',
            'Save once in this profile and its backups? Visible in the open, unlocked app for 24 hours '
            'from the due time. No action will run.')
        if messagebox.askyesno(chat.t('تذكير محلي', 'Local reminder'),
                               f'{notice}\n\n{stamp}\n{label}', parent=chat, default='no'):
            if not current():
                raise ValueError
            store.create(label, due)
            chat.input.delete('1.0', 'end')
            chat.input.edit_reset()
            chat.status.configure(text=chat.t('حُفظ التذكير ', 'Reminder saved ') + stamp)
    except _ERRORS:
        if chat.winfo_exists():
            chat.status.configure(text=chat.t('تعذر الحفظ. تحقق من الجلسة والذاكرة والموعد وأزل المرفقات.',
                                              'Cannot save. Check session, memory and time. Remove attachments.'))
    except TclError:
        pass  # Window closed during confirmation.
    finally:
        chat._confirming_reminder = False
    return True
