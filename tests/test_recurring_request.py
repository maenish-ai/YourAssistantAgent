import pytest

from yaa_lite.ui.recurring_request import recurring_request


@pytest.mark.parametrize('raw, period, budget, label', [
    ('Remind me every day for 3 days to Read', 86400, 3, 'Read'),
    ('Remind me every week for 4 weeks to Call', 604800, 4, 'Call'),
    ('ذكّرني كل يوم لمدة ٣ أيام بقراءة كتاب', 86400, 3, 'بقراءة كتاب'),
    ('ذكرني كل أسبوع لمدة ٤ أسابيع بالاتصال', 604800, 4, 'بالاتصال'),
    ('ذَكِّرْنِي كل اسبوع لمدة ٣٦٥ أسبوعًا بِشِراء ٢ لتر ماء', 604800, 365, 'بِشِراء ٢ لتر ماء'),
    ('  Please REMIND ME EVERY DAY FOR 2 DAYS TO  Upload ZIP to GitHub  ', 86400, 2,
     'Upload ZIP to GitHub'),
    ('ذكرني كل يوم لمدة ٣٦٥ يومًا ' + 'أ' * 300, 86400, 365, 'أ' * 300),
])
def test_recurring_reminder(raw, period, budget, label):
    assert recurring_request(raw) == (period, budget, label)


@pytest.mark.parametrize('text', [
    'Please remind me in 2 hours to Read', 'ذكرني بعد ٥ دقائق بالاتصال',
    'Can you remind me every day?', 'كيف أكتب ذكرني كل يوم؟', 'Remind me everything', '',
])
def test_other_input_is_untouched(text):
    assert recurring_request(text) is None


@pytest.mark.parametrize('text', [
    'Remind me every', 'Remind me every day to Call', 'Remind me every day for 3 weeks to Read',
    'Remind me every week for 3 days to Read', 'Remind me every hour for 2 hours to Read',
    'Remind me every day for 3 days and 2 hours to Read',
    'Remind me every day for 3 days to 2 hours to Read',
    'Remind me every week for 4 weeks to in 30 minutes Call',
    'Remind me every day for 3 days to ', 'Remind me every day for 3 days to ' + 'x' * 301,
    'Remind me every day for 3 أيام to Read', 'ذكرني كل يوم لمدة ٣ weeks بالاتصال',
    'ذكرني كل يوم لمدة ٣ أسابيع بالاتصال', 'ذكرني كل أسبوع لمدة ٤ أيام بالاتصال',
    'ذكرني كل يوم لمدة ٣ أيام و ساعتين بالاتصال', 'ذكرني كل يوم لمدة ٣ أيام، و٣٠ دقيقة بالاتصال',
    'ذكرني كل يوم لمدة ٣ أيام بعد ساعة بالاتصال', 'ذكرني كل يوم لمدة ٣ أيام ونصف بالاتصال',
    'ذكرني كل يوم لمدة ٣ أيام الساعة ٨ بالاتصال', 'ذكرني كل يوم لمدة ٣ أيام',
    'Remind me every2 days for 4 days to Call',
])
def test_invalid_or_ambiguous_explicit_command(text):
    with pytest.raises(ValueError):
        recurring_request(text)


@pytest.mark.parametrize('count', ['0', '1', '366', '9999', '-1', '2.5', '٣٦٦'])
def test_budget_bounds(count):
    with pytest.raises(ValueError):
        recurring_request(f'Remind me every week for {count} weeks to Call')


@pytest.mark.parametrize('control', ['\n', '\t', '\x00', '\u202e', '\u200f', '\u2028', '\u2029'])
def test_unsafe_character_in_command_or_label(control):
    for text in (f'Remind me{control} every week for 2 weeks to Read',
                 f'ذكرني كل يوم لمدة ٣ أيام بال{control}اتصال'):
        with pytest.raises(ValueError):
            recurring_request(text)


@pytest.mark.parametrize('raw', [
    'Remind me every day for 3 days to Read at 7',
    'Remind me every week for 4 weeks to Call at noon',
    'Remind me every day for 3 days to Call 5pm',
    'ذكرني كل أسبوع لمدة ٤ أسابيع بالاتصال الساعة السادسة',
    'ذكرني كل يوم لمدة ٣ أيام بالمشي ١٢:٣٠',
])
def test_reject_conflicting_time_in_body(raw):
    with pytest.raises(ValueError):
        recurring_request(raw)
