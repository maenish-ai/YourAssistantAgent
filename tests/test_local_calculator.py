import pytest

from yaa_lite.agent.calculator import calculate, requested_expression


@pytest.mark.parametrize(('expression', 'result'), [
    ('(٢ + ٣) × ٤', '20'),
    ('۰٫۱ + ٠٫٢', '0.3'),
    ('٢×٣÷٤', '1.5'),
    ('−2 * -(3 + 1)', '8'),
    ('-0', '0'),
    ('١٥٪ من ٢٠٠', '30'),
    ('7.5% of 240', '18'),
])
def test_local_decimal_arithmetic(expression, result):
    assert calculate(expression) == result


@pytest.mark.parametrize('expression', ['1/0', '2**3', '4//3', 'abs(1)', '2 # comment', '', '1' * 161])
def test_unsupported_arithmetic_does_not_run(expression):
    with pytest.raises(ValueError):
        calculate(expression)


@pytest.mark.parametrize("text", [
    "احسب لي تكلفة شراء جهازين",
    "كم يساوي ٣٠ دولار بالدينار؟",
    "قديش بيطلع الملف 2026-12-05.zip؟",
    "2026-12-05",
    "كم يساوي ١٩٨٤؟",
    "احسب ١٠٪ من سعر اللابتوب",
])
def test_non_arithmetic_message_keeps_existing_routing(text):
    assert requested_expression(text) is None
