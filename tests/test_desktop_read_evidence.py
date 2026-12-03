import json
from threading import Event
from types import SimpleNamespace

import pytest

from yaa_lite.remote.desktop_agent import run_desktop_task


class ReadRuntime:
    def __init__(self, tools_to_call):
        self.tools_to_call = iter(tools_to_call)
        self.results = []

    def native_turn(self, _profile, messages, **_options):
        if messages[-1]['role'] == 'tool':
            self.results.append(json.loads(messages[-1]['content']))
        tool = next(self.tools_to_call, None)
        if tool is None:
            return {'content': 'كل القوائم فارغة'}
        return {'tool_calls': [{'id': tool, 'name': tool, 'arguments': {}}]}


@pytest.mark.parametrize(('tool', 'read_response'), [
    ('list_windows', {'ok': False, 'error': 'desktop locked', 'windows': []}),
    ('list_browser_tabs', {'ok': False, 'error': 'browser unavailable', 'tabs': []}),
    ('list_browser_tabs', {'ok': True, 'tabs': None}),
    ('observe_desktop', {'error': 'accessibility unavailable', 'elements': []}),
])
def test_rejected_desktop_read_is_not_reported_as_observed_empty_list(tool, read_response):
    method = 'observe' if tool == 'observe_desktop' else tool
    desktop = SimpleNamespace(cancel=Event(), **{method: lambda *_: read_response})
    runtime = ReadRuntime([tool])
    outcomes = []
    checkpoints = []

    result = run_desktop_task(runtime, desktop, 'افحص حالة الجهاز', lambda _: None,
                              report_outcome=outcomes.append, checkpoint=lambda *step: checkpoints.append(step))

    assert result.startswith('تعذرت قراءة البيانات')
    assert outcomes == ['failed']
    assert checkpoints == [(1, tool, 'pending'), (1, tool, 'rejected')]
    assert runtime.results[0]['ok'] is False


def test_actual_empty_observation_after_rejected_read_remains_available():
    desktop = SimpleNamespace(cancel=Event(), list_browser_tabs=lambda _: {'ok': False, 'error': 'unavailable'},
                              list_windows=lambda: {'windows': []})
    runtime = ReadRuntime(['list_browser_tabs', 'list_windows'])
    outcomes = []
    checkpoints = []

    result = run_desktop_task(runtime, desktop, 'افحص حالة الجهاز', lambda _: None,
                              report_outcome=outcomes.append, checkpoint=lambda *step: checkpoints.append(step))

    assert result.startswith('نجحت بعض الخطوات')
    assert outcomes == ['unverified']
    assert checkpoints[-1] == (2, 'list_windows', 'returned')
    assert runtime.results[-1]['windows'] == []



def test_successful_retry_disambiguates_an_empty_list_from_a_failed_read():
    readings = iter([{'ok': False}, {'windows': []}])
    desktop = SimpleNamespace(cancel=Event(), list_windows=lambda: next(readings))
    runtime = ReadRuntime(['list_windows', 'list_windows'])
    result = run_desktop_task(runtime, desktop, 'افحص حالة الجهاز', lambda _: None)
    assert result == 'كل القوائم فارغة'
    assert runtime.results[-1]['windows'] == []
