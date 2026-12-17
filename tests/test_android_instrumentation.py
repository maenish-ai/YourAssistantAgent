from pathlib import Path

import pytest

from scripts.verify_android_instrumentation import PACKAGE, REQUIRED, verify


def output():
    for suite, method in sorted(REQUIRED):
        for code in (1, 0):
            yield f'INSTRUMENTATION_STATUS: class={PACKAGE}{suite}\r\n'
            yield f'INSTRUMENTATION_STATUS: test={method}\r\n'
            yield f'INSTRUMENTATION_STATUS_CODE: {code}\r\n'
    yield 'INSTRUMENTATION_CODE: -1\r\n'


def test_named_device_cases():
    assert verify(output()) == 11
    folder = Path(__file__).resolve().parents[1] / 'android/app/src/androidTest/java/ai/maenish/yourassistant'
    for suite, method in REQUIRED:
        assert f'void {method}(' in (folder / f'{suite}.java').read_text(encoding='utf-8')


@pytest.mark.parametrize('lines', [
    [], ['INSTRUMENTATION_CODE: -1'], list(output())[:-1], list(output())[6:],
    list(output())[3:], list(output()) + ['INSTRUMENTATION_FAILED: crash'],
    list(output())[:-1] + ['INSTRUMENTATION_CODE: 0'],
])
def test_incomplete_or_crashed(lines):
    with pytest.raises(ValueError):
        verify(lines)


@pytest.mark.parametrize('code', [-1, -2, -3, -4])
def test_failure_and_skips_do_not_print_raw_output(code):
    lines = list(output())
    lines[5:6] = ['INSTRUMENTATION_STATUS: stack=private detail', f'INSTRUMENTATION_STATUS_CODE: {code}']
    with pytest.raises(ValueError) as failure:
        verify(lines)
    assert 'private detail' not in str(failure.value)
