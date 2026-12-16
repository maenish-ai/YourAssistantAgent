"""Resolve explicit local reminder times without guessing across clock changes."""
from datetime import date, datetime, timedelta, timezone
import math


def resolve_due(day: str | date, hour: int, minute: int, now: float) -> datetime:
    """Return an unambiguous future local time within 365 calendar days."""
    if type(hour) is not int or type(minute) is not int or not (0 <= hour < 24 and 0 <= minute < 60):
        raise ValueError('Invalid clock time')
    if type(now) not in (float, int):
        raise ValueError('Invalid current timestamp')
    try:
        if not math.isfinite(now):
            raise ValueError('Invalid current timestamp')
        today = datetime.fromtimestamp(now).date()
        if type(day) is str and day in ('today', 'tomorrow'):
            day = today + timedelta(days=int(day == 'tomorrow'))
        if type(day) is not date or not 0 <= (day - today).days <= 365:
            raise ValueError('Invalid reminder date')

        wall = datetime(day.year, day.month, day.day, hour, minute)
        # System local time rules apply to naive timestamps. Fixed offsets from
        # astimezone() alone cannot identify a repeated or skipped clock time.
        candidates = {wall.replace(fold=fold).timestamp() for fold in (0, 1)}
        valid = [stamp for stamp in candidates if datetime.fromtimestamp(stamp) == wall]
        if len(valid) != 1 or valid[0] <= now:
            raise ValueError('Choose a future local time that occurs exactly once')
        return datetime.fromtimestamp(valid[0], timezone.utc).astimezone()
    except (OSError, OverflowError) as exc:
        raise ValueError('Unsupported local timestamp') from exc
