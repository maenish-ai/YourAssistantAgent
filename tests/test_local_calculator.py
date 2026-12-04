import pytest

from yaa_lite.agent.calculator import calculate


@pytest.mark.parametrize(('expression', 'result'), [
    ('(٢ + ٣) × ٤', '20'),
    ('۰٫۱ + ٠٫٢', '0.3'),
    ('٢×٣÷٤', '1.5'),
    ('−2 * -(3 + 1)', '8'),
    ('-0', '0'),
])
def test_local_decimal_arithmetic(expression, result):
    assert calculate(expression) == result


@pytest.mark.parametrize('expression', ['1/0', '2**3', '4//3', 'abs(1)', '2 # comment', '', '1' * 161])
def test_unsupported_arithmetic_does_not_run(expression):
    with pytest.raises(ValueError):
        calculate(expression)
