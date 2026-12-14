import os
import re
from pathlib import Path
import subprocess
import sys

import pytest

from yaa_lite.ui.document import document_request


@pytest.mark.parametrize('command', ['حوّل إلى وورد', 'احفظ النص كملف Word', 'صدّر هذا النص إلى docx',
                                     'Convert this text to Word', 'Please save as a Word document',
                                     'export the text to DOCX', 'حول هالنص لوورد'])
def test_literal_body(command):
    payload = '  أَهْلًا 🌍\nUpload ZIP to GitHub: test  '
    assert document_request(command + ': ' + payload) == payload
    assert document_request(command + '\n' + payload) == payload


@pytest.mark.parametrize('text', ['كيف أحول إلى وورد: مثال', 'Do not save as Word: x',
                                  'Example: convert to Word: x', 'Upload ZIP to GitHub',
                                  'Convert this to Word and send: x', 'What is a Word document?'])
def test_ordinary_chat(text):
    assert document_request(text) is None


@pytest.mark.parametrize('case', ['save', 'retry', 'cancel', 'attachment', 'private', 'busy', 'oversize',
                                  'reminder', 'reminder_cancel', 'reminder_switch', 'reminder_unlock'])
def test_configured_document_requests_in_isolated_process(case):
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [sys.executable, '-m', 'pytest', '-q', '--import-mode=importlib',
         f'tests/desktop_document_cases.py::test_configured_desktop_document_flow[{case}]'],
        cwd=root, env=dict(os.environ, PYTHONPATH=str(root / 'src'), PYTHONUTF8='1'),
        capture_output=True, encoding="utf-8", errors="replace", timeout=90,
    )
    output = result.stdout + result.stderr
    if result.returncode and os.environ.get("GITHUB_ACTIONS") == "true":
        for line in output.splitlines():
            if re.fullmatch(r"::error::[A-Za-z0-9_. -]+", line):
                print(line, file=sys.__stdout__, flush=True)
    assert result.returncode == 0, output
    if '1 skipped' in output:
        pytest.skip('Tk display unavailable in isolated interpreter')
    assert '1 passed' in output, output
