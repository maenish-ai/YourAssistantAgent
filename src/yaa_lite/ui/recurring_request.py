"""Bounded daily and weekly reminder commands with literal labels."""
import re
import unicodedata


_PREFIX = re.compile(
    r'(?:(?:please\s+)?remind\s+me\s+every|'
    r'ذ[\u064b-\u0652]*ك[\u064b-\u0652]*ر[\u064b-\u0652]*ن[\u064b-\u0652]*ي\s+كل)(?=\b|\d)',
    re.IGNORECASE,
)
_DAY = 86400
_ENGLISH = (
    (_DAY, re.compile(r' +day +for +(\d{1,3}) +days +to +(.+)', re.I)),
    (7 * _DAY, re.compile(r' +week +for +(\d{1,3}) +weeks +to +(.+)', re.I)),
)
_ARABIC = (
    (_DAY, re.compile(r' +يوم +لمدة +(\d{1,3}) +(?:[أا]يام|يومًا|يوماً|يوما|يوم) +(.+)')),
    (7 * _DAY, re.compile(r' +[أا]سبوع +لمدة +(\d{1,3}) +(?:[أا]سابيع|[أا]سبوع(?:ًا|اً|ا)?) +(.+)')),
)
_EXTRA_DELAY = re.compile(
    r'[,،+ ]*(?:و *|and +)?(?:بعد\b|كل\b|لمدة\b|in\b|after\b|every\b|for +\d|'
    r'\d+ *(?:minutes?|hours?|days?|weeks?|دقائق|دقيقة|ساعات|ساعة|[أا]يام|يوم|[أا]سابيع|[أا]سبوع)\b|'
    r'\d+[:٫]\d|at +\d|الساعة\b|نصف\b|ربع\b|ثلث\b|ساعة\b|ساعتين\b|دقيقة\b|دقيقتين\b|'
    r'يوم(?:ين)?\b|[أا]سبوع(?:ين)?\b|half\b|quarter\b)', re.I,
)
# A time elsewhere in a label could silently contradict the fixed interval.
_CLOCK = re.compile(
    r'(?<!\w)(?:at +(?:\d|noon\b|midnight\b)|(?:عند +)?الساعة +|\d{1,2}:\d{2}\b|'
    r'\d{1,2} *(?:am|pm)\b|starting +(?:on |today\b|tomorrow\b)|ابتداءً? +من +)', re.I)
_FORBIDDEN = {'Cc', 'Cf', 'Zl', 'Zp'}


def recurring_request(raw):
    """Return period, occurrence budget and label. Reject invalid explicit commands locally."""
    text = raw.strip()
    prefix = _PREFIX.match(text)
    if not prefix:
        clean = ''.join(c for c in text[:400] if unicodedata.category(c) not in _FORBIDDEN)
        if _PREFIX.match(clean):
            raise ValueError
        return None
    if len(raw) > 400 or any(unicodedata.category(c) in _FORBIDDEN for c in raw):
        raise ValueError
    patterns = _ARABIC if text.startswith('ذ') else _ENGLISH
    for period, pattern in patterns:
        match = pattern.fullmatch(text, prefix.end())
        if match:
            budget = int(match[1])
            label = match[2].strip()
            if (2 <= budget <= 365 and 1 <= len(label) <= 300
                    and not _EXTRA_DELAY.match(label) and not _CLOCK.search(label)):
                return period, budget, label
    raise ValueError
