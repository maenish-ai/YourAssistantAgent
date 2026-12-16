"""Explicit desktop reminders. Never interpret the label as another command."""
from datetime import datetime, timedelta
import re
import time
import unicodedata
from tkinter import TclError, messagebox

from .calendar_request import calendar_request
from .local_due import resolve_due
from .recurring_request import recurring_request
from .reminders import Reminders, _ERRORS

_PREFIX = re.compile(r'(?:(?:please\s+)?remind\s+me\s+in|ذ[\u064b-\u0652]*ك[\u064b-\u0652]*ر[\u064b-\u0652]*ن[\u064b-\u0652]*ي\s+بعد)(?=\b|\d)', re.I)
_UNITS = {'minute': 60, 'minutes': 60, 'دقيقة': 60, 'دقائق': 60,
          'hour': 3600, 'hours': 3600, 'ساعة': 3600, 'ساعات': 3600,
          'day': 86400, 'days': 86400, 'يوم': 86400, 'أيام': 86400, 'ايام': 86400}
_DELAY = re.compile(r' +(?:(\d{1,6}) +)?((?ai:' + '|'.join(_UNITS) + r')) +(.+)')
_EXTRA_DELAY = re.compile(
    r'[,،+ ]*(?:و *\d|(?:و *|and +)?(?:\d+ *(?:' + '|'.join(_UNITS) + r')\b|'
    r'نصف|نص |ربع|ثلث|ساعة|ساعتين|دقيقة|دقيقتين|يومين|يوم\b|إلا |الا |half\b|quarter\b))', re.I)


def reminder_request(raw):
    """Return None for ordinary chat and raise for invalid explicit requests."""
    text = raw.strip()
    prefix = _PREFIX.match(text)
    if not prefix:
        # A direction mark inside a command must not route its content to chat.
        clean = ''.join(c for c in text[:400] if unicodedata.category(c) != 'Cf')
        if _PREFIX.match(clean):
            raise ValueError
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
    english = prefix.group()[0] != 'ذ'
    if english != unit.isascii():
        raise ValueError
    if english:
        if not re.match('to +', label, re.I):
            raise ValueError
        label = label[3:].strip()
    if (not 0 < delay <= 365 * 86400 or not 1 <= len(label) <= 300
            or _EXTRA_DELAY.match(label)):
        raise ValueError
    return delay, label


def handle_reminder(chat, raw):
    if getattr(chat, '_confirming_reminder', False):
        return True
    try:
        calendar = calendar_request(raw)
        if calendar:
            day, hour, minute, label = calendar
            due = resolve_due(day, hour, minute, time.time())
    except (ValueError, OSError, OverflowError):
        chat.status.configure(text=chat.t(
            'اختر موعدًا محليًا مستقبليًا خلال ٣٦٥ يومًا دون التباس التوقيت، مثل «ذكّرني غدًا الساعة ١٤:٣٠ بالاتصال».',
            'Choose an unambiguous future local time within 365 days, e.g. “Remind me tomorrow at 14:30 to call”.'))
        return True
    try:
        repeat = None if calendar else recurring_request(raw)
    except ValueError:
        chat.status.configure(text=chat.t('مثال «ذكّرني كل يوم لمدة ٣ أيام بشرب الماء»',
                                          'Try “Remind me every day for 3 days to drink water”'))
        return True
    if calendar:
        period, budget = 0, 1
    elif repeat:
        period, budget, label = repeat
        delay = period
    else:
        try:
            request = reminder_request(raw)
        except ValueError:
            chat.status.configure(text=chat.t('مثال «ذكّرني بعد ٢٠ دقيقة بشرب الماء»',
                                              'Try “Remind me in 20 minutes to drink water”'))
            return True
        if request is None:
            return False
        delay, label = request
        period, budget = 0, 1
    composer = chat.input
    sid = chat.session_id
    store = Reminders(chat.db)

    def current():
        if (not chat.winfo_exists() or not chat.winfo_manager() or chat.session_id != sid
                or chat.db is not store.db or not store.active() or getattr(chat, 'busy', False)
                or getattr(chat, 'attachments', None) or getattr(chat, '_v300_branch_cancel', None) is not None
                or getattr(chat, '_v300_mic_active', False) or chat.input is not composer
                or composer.get('1.0', 'end-1c') != raw):
            return False
        session = store.db.get_session(sid)
        return session and not session.get('is_private') and session.get('memory_enabled')

    chat._confirming_reminder = True
    try:
        if not current():
            raise ValueError
        if not calendar:
            due = datetime.fromtimestamp(int(time.time()) + delay).astimezone()
        stamp = due.isoformat(sep=' ')
        notice = chat.t(
            'حفظ تذكير واحد في الملف الشخصي ونسخه الاحتياطية؟ يظهر داخل التطبيق المفتوح بعد فك القفل '
            'لمدة ٢٤ ساعة من الموعد دون تنفيذ أي أمر.',
            'Save once in this profile and its backups? Visible in the open, unlocked app for 24 hours '
            'from the due time. No action will run.')
        if period:
            last = due + timedelta(seconds=period * (budget - 1))
            final = last.isoformat(sep=' ')
            hours = period // 3600
            notice = chat.t(
                f'حفظ {budget} تذكيرات بفاصل ثابت قدره {hours} ساعة في الملف الشخصي ونسخه الاحتياطية؟ '
                'تظهر داخل التطبيق المفتوح بعد فك القفل دون تنفيذ أي أمر. '
                'قد تتغير الساعة المحلية مع التوقيت الصيفي. تنتهي المهلة بعد 24 ساعة من آخر موعد.'
                f'\nآخر موعد بالتوقيت الثابت: {final}\nأول موعد',
                f'Save {budget} reminders every {hours} hours in this profile and its backups? '
                'Visible in the open, unlocked app. No action will run. Local time can shift with daylight saving. '
                f'Expires 24 hours after the last occurrence.\nLast at fixed offset: {final}\nFirst due')
        if messagebox.askyesno(chat.t('تذكير محلي', 'Local reminder'),
                               f'{notice}\n\n{stamp}\n{label}', parent=chat, default='no'):
            if not current():
                raise ValueError
            # A date rollover or zone change can alter a relative calendar request.
            if calendar and resolve_due(day, hour, minute, time.time()) != due:
                raise ValueError
            store.create(label, due, period=period, budget=budget)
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
