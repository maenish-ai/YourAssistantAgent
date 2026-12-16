from datetime import date

import pytest

from yaa_lite.ui.calendar_request import calendar_request


@pytest.mark.parametrize('raw, day, hour, minute, label', [
    ('Remind me tomorrow at 14:30 to Read', 'tomorrow', 14, 30, 'Read'),
    ('Remind me on 2030-03-02 at 09:00 to Read', date(2030, 3, 2), 9, 0, 'Read'),
    ('ذكّرني غدًا الساعة ١٤:٣٠ بالاتصال', 'tomorrow', 14, 30, 'بالاتصال'),
    ('ذكرني يوم ٢٠٣٠-٠٣-٠٢ الساعة ٩:٠٠ بالاتصال', date(2030, 3, 2), 9, 0, 'بالاتصال'),
    ('ذَكِّرْنِي اليوم الساعة ٠:٠٠ بِشِراء ٢ لتر ماء', 'today', 0, 0, 'بِشِراء ٢ لتر ماء'),
    ('Please REMIND ME TODAY AT 23:59 TO  Upload ZIP to GitHub ', 'today', 23, 59, 'Upload ZIP to GitHub'),
    ('Remind me on 2028-02-29 at 7:05 to ' + 'x' * 300, date(2028, 2, 29), 7, 5, 'x' * 300),
])
def test_parse_calendar(raw, day, hour, minute, label):
    assert calendar_request(raw) == (day, hour, minute, label)


@pytest.mark.parametrize('day', ['غدا', 'غداً', 'غدًا', 'بكرا'])
def test_tomorrow_spellings(day):
    assert calendar_request(f'ذكرني {day} الساعة 9:02 بالقراءة') == ('tomorrow', 9, 2, 'بالقراءة')


@pytest.mark.parametrize('raw', [
    'ذكرني كل يوم لمدة ٣ أيام بالقراءة', 'ذكرني بعد ساعة بالاتصال',
    'Remind me every day for 2 days to Call', 'Remind me in 1 day to Call',
    'Can you remind me tomorrow at 14:30 to Read?', 'ذكرني باسم الكتاب', 'Remind me once',
])
def test_unrelated(raw):
    assert calendar_request(raw) is None


@pytest.mark.parametrize('raw', [
    'ذكرني غدا الساعة ٩:٠٠ و١٠:٣٠ بالاتصال', 'ذكرني غدا الساعة ٩:٠٠ AST بالاتصال',
    'Remind me today', 'Remind me tomorrow at 14:30', 'Remind me on 2027-02-29 at 10:30 to Read',
    'Remind me on 2030-3-2 at 10:30 to Read', 'ذكرني يوم ٢٠٣٠-١٣-٠٢ الساعة ٩:٠٠ بالاتصال',
    'ذكرني اليوم الساعة ٢٤:٠٠ بالمراجعة', 'ذكرني غدا الساعة 9:60 بالاتصال',
    'Remind me today at 13:1 to Read', 'Remind me tomorrow at 9:00 PM to Read',
    'Remind me today at 11:30 UTC to Read', 'ذكرني اليوم الساعة 9:10 م بالاتصال',
    'ذكرني اليوم الساعة 9:10 مساءً بالاتصال', 'ذكرني غدا الساعة 9:10 بتوقيت الأردن بالاتصال',
    'ذكرني بكرا الساعة 9:00 +03:00 بالاتصال', 'ذكرني غدا الساعة 9:00 و ١٠:٣٠ بالاتصال',
    'ذكرني اليوم الساعة 09:00 بعد ساعة بالاتصال', 'ذكرني غدا الساعة ٩:٠٠ بالاتصال الساعة ١٠',
    'Remind me tomorrow at 14:30 to Read at noon', 'Remind me today at 09:00 to Read 10:00',
    'Remind me today at 09:00 to Read PST', 'Remind me today at 09:00 to Call Asia/Amman',
    'Remind me today at 09:00 to Read tomorrow', 'Remind me today at 9:00 to ' + 'x' * 301,
])
def test_invalid_or_ambiguous(raw):
    with pytest.raises(ValueError):
        calendar_request(raw)


@pytest.mark.parametrize('control', ['\t', '\x00', '\n', '\u202e', '\u200f', '\u2028', '\u2029'])
def test_control_in_command_or_label(control):
    for raw in (f'Remind me{control} tomorrow at 09:00 to Read',
                f'ذكرني غدا الساعة ٩:٠٠ بال{control}اتصال'):
        with pytest.raises(ValueError):
            calendar_request(raw)
