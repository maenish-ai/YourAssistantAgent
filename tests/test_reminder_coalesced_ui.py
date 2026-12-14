from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from yaa_lite.ui.reminders import ReminderWindow


@pytest.mark.parametrize('language, prefix', [
    ('ar', 'إجمالي المواعيد السابقة التي تم تخطيها لمعالجة أحدث موعد مستحق فقط '),
    ('en', 'Total earlier occurrences skipped when processing only the latest due occurrence '),
])
@pytest.mark.parametrize('count', [0, 1, 23])
def test_selected_schedule_shows_cumulative_skip_count(language, prefix, count):
    row = dict(body='Reminder', paused=False, search_path=None, path=None, sampled_at=None,
               expires=1900000000, offset_minutes=0, coalesced=count)
    window = SimpleNamespace(listing=SimpleNamespace(curselection=lambda: (1,)),
                             rows=[dict(row, coalesced=7), row], info=Mock(),
                             t=lambda ar, en: ar if language == 'ar' else en)
    ReminderWindow.describe(window)
    lines = window.info.configure.call_args.kwargs['text'].splitlines()
    assert lines[0] == 'Reminder'
    assert lines[1:-1] == ([prefix + str(count)] if count else [])
    assert lines[-1].startswith('ينتهي ' if language == 'ar' else 'Expires ')
