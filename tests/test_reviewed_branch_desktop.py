"""Keep process-global application patches out of unrelated unit tests."""
import os
from pathlib import Path
import subprocess
import sys

import pytest


@pytest.mark.parametrize('case', [
    'test_desktop_review_click_is_local_and_single_use',
    'test_desktop_stop_during_read_prevents_next_dispatch',
    'test_missing_read_recovery_requires_exact_confirmation',
    'test_interrupted_read_recovery_requires_confirmation[False]',
    'test_interrupted_read_recovery_requires_confirmation[True]',
    'test_interrupted_read_recovery_requires_confirmation[states]',
    'test_closing_chat_cancels_local_read_before_new_chat',
    'test_revocation_before_poll_suppresses_terminal_success',
])
def test_reviewed_desktop_in_isolated_process(case):
    root = Path(__file__).resolve().parents[1]
    env = dict(os.environ, PYTHONPATH=str(root / 'src'), PYTHONUTF8='1')
    result = subprocess.run(
        [sys.executable, '-m', 'pytest', '-q', '--import-mode=importlib',
         f'tests/desktop_branch_cases.py::{case}'],
        cwd=root, env=env, capture_output=True, text=True, timeout=90,
    )
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    if '1 skipped' in output:
        pytest.skip('Tk display unavailable in isolated interpreter')
    assert '1 passed' in output, output
