"""Parse explicit one-off local calendar reminders without consulting the clock."""
from datetime import date
import re
import unicodedata


_ARABIC_TOMORROW = r'(?:غد(?:ًا|اً|ا)?|بكرا)'
_PREFIX = re.compile(
    r'(?:(?:please\s+)?remind\s+me\s+(?P<en>today|tomorrow|on)|'
    r'ذ[\u064b-\u0652]*ك[\u064b-\u0652]*ر[\u064b-\u0652]*ن[\u064b-\u0652]*ي\s+'
    r'(?P<ar>اليوم|' + _ARABIC_TOMORROW + r'|يوم))(?=\b|\d|\s|$)', re.I)
_DATE = re.compile(r' +(\d{4})-(\d{2})-(\d{2})')
_ENGLISH = re.compile(r' +at +(\d{1,2}):(\d{2}) +to +(.+)', re.I)
_ARABIC = re.compile(r' +الساعة +(\d{1,2}):(\d{2}) +(.+)')
_FORBIDDEN = {'Cc', 'Cf', 'Zl', 'Zp'}
# The Arabic form has no separator between the time and the literal label.
_CONFLICT = re.compile(
    r'(?<!\w)(?:at +(?:\d|noon\b|midnight\b)|(?:و|ب)?الساعة\b|و?\d{1,2} *: *\d|'
    r'\d{1,2} *(?:[ap]\.?m\.?|ص|م)\b|\d{4}-\d{2}-\d{2}\b|'
    r'today\b|tomorrow\b|اليوم\b|' + _ARABIC_TOMORROW + r'\b|'
    r'(?:utc|gmt|ast|gst|[ecmp][sd]t|ce(?:st|t)|bst|ist|jst|eest|eet|z)\b|'
    r'(?:africa|america|asia|australia|europe|pacific|atlantic|indian)/|'
    r'(?:ب|حسب )توقيت\b|توقيت\b|صباح[اً]*\b|مساء[اً]*\b|ظهرا?\b|[+-]\d{2}:?\d{2}\b)', re.I)
_EXTRA = re.compile(
    r'[,،+ ]*(?:و *|and +|or +|أو +)?(?:[ap]\.?m\.?\b|ص\b|م\b|بعد\b|كل\b|'
    r'in +\d|after +\d|every\b|\d+ *(?:hours?|minutes?|دقائق|دقيقة|ساعات|ساعة)\b|[+-]\d)', re.I)


def calendar_request(raw):
    """Return a relative day or date, hour, minute and literal reminder label."""
    text = raw.strip()
    prefix = _PREFIX.match(text)
    if not prefix:
        clean = ''.join(c for c in text[:400] if unicodedata.category(c) not in _FORBIDDEN)
        if _PREFIX.match(clean):
            raise ValueError
        return None
    if len(raw) > 400 or any(unicodedata.category(c) in _FORBIDDEN for c in raw):
        raise ValueError
    english = prefix['en'] is not None
    name = (prefix['en'] or prefix['ar']).lower()
    pos = prefix.end()
    if name in ('on', 'يوم'):
        parts = _DATE.match(text, pos)
        if not parts:
            raise ValueError
        day = date(*map(int, parts.groups()))
        pos = parts.end()
    else:
        day = 'today' if name in ('today', 'اليوم') else 'tomorrow'
    match = (_ENGLISH if english else _ARABIC).fullmatch(text, pos)
    if not match:
        raise ValueError
    hour, minute = int(match[1]), int(match[2])
    label = match[3].strip()
    if (hour > 23 or minute > 59 or not 1 <= len(label) <= 300
            or _EXTRA.match(label) or _CONFLICT.search(label)):
        raise ValueError
    return day, hour, minute, label
