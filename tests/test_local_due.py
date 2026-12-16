from datetime import date, datetime, timedelta
import time

import pytest

from yaa_lite.ui.local_due import resolve_due


@pytest.fixture
def eastern():
    if not hasattr(time, 'tzset'):
        pytest.skip('System timezone changes unavailable')
    try:
        with pytest.MonkeyPatch.context() as patch:
            patch.setenv('TZ', 'EST5EDT,M3.2.0/2,M11.1.0/2')
            time.tzset()
            if (datetime(2026, 1, 1).astimezone().utcoffset() != timedelta(hours=-5)
                    or datetime(2026, 7, 1).astimezone().utcoffset() != timedelta(hours=-4)):
                pytest.skip('System lacks POSIX daylight saving rules')
            yield
    finally:
        time.tzset()


@pytest.mark.parametrize('day,offset', [('today', 0), ('tomorrow', 1), (date(2028, 2, 29), 1)])
def test_local_calendar_and_exact_minute(day, offset):
    now = datetime(2028, 2, 28, 10, 45, 59, 500000)
    due = resolve_due(day, 10, 46, now.timestamp())
    expected = datetime(2028, 2, 28 + offset, 10, 46)
    assert due.utcoffset() is not None
    assert due.replace(tzinfo=None) == expected
    assert due.timestamp() == expected.timestamp()


def test_calendar_limit_allows_late_time_on_last_day():
    now = datetime(2028, 2, 28, 10)
    last = now.date() + timedelta(days=365)
    assert resolve_due(last, 23, 59, now.timestamp()).date() == last
    with pytest.raises(ValueError):
        resolve_due(last + timedelta(days=1), 0, 0, now.timestamp())


@pytest.mark.parametrize('day,hour,minute', [
    ('today', 10, 30), ('today', 10, 29), (date(2028, 2, 27), 23, 59),
    ('yesterday', 11, 0), ('2028-02-29', 11, 0), (None, 11, 0),
    (datetime(2028, 2, 29), 11, 0), ('tomorrow', 24, 0), ('tomorrow', -1, 0),
    ('tomorrow', 0, 60), ('tomorrow', 1, -1), ('tomorrow', False, 0),
    ('tomorrow', 0, True), ('tomorrow', 10.5, 0), ('tomorrow', 10, '30'),
])
def test_reject_invalid_or_past(day, hour, minute):
    with pytest.raises(ValueError):
        resolve_due(day, hour, minute, datetime(2028, 2, 28, 10, 30).timestamp())


@pytest.mark.parametrize('now', [None, True, '0', float('nan'), float('inf'), -float('inf'), 10**400])
def test_invalid_timestamp(now):
    with pytest.raises(ValueError):
        resolve_due('tomorrow', 12, 0, now)


@pytest.mark.parametrize('day,hour', [(date(2026, 3, 8), 2), (date(2026, 11, 1), 1)])
def test_reject_skipped_and_repeated_clock_times(eastern, day, hour):
    with pytest.raises(ValueError):
        resolve_due(day, hour, 30, datetime.combine(day, datetime.min.time()).timestamp())


def test_reject_repeated_time_even_if_first_occurrence_passed(eastern):
    now = datetime(2026, 11, 1, 1, 45, fold=0)
    with pytest.raises(ValueError):
        resolve_due('today', 1, 30, now.timestamp())


@pytest.mark.parametrize('month,day,elapsed,offset', [(3, 7, 23, -4), (10, 31, 25, -5)])
def test_tomorrow_uses_target_offset(eastern, month, day, elapsed, offset):
    now = datetime(2026, month, day, 12).timestamp()
    due = resolve_due('tomorrow', 12, 0, now)
    assert due.timestamp() - now == elapsed * 3600
    assert due.utcoffset() == timedelta(hours=offset)
