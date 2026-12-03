from threading import Event
from types import SimpleNamespace

import pytest

from yaa_lite.remote.desktop_agent import run_desktop_task


class ActionRuntime:
    def __init__(self, continue_once=False):
        self.turns = 0
        self.continue_once = continue_once

    def native_turn(self, *_args, **_kwargs):
        self.turns += 1
        if self.turns == 1 or self.continue_once:
            return {'tool_calls': [{'id': 'click', 'name': 'click_element', 'arguments': {'id': 'button'}}]}
        return {'content': 'اكتملت المهمة'}


@pytest.mark.parametrize('response', [None, {'ok': True}])
def test_actuation_with_malformed_evidence_cannot_be_retried_by_planner(response):
    calls = []
    checkpoints = []
    outcomes = []

    def click(target):
        calls.append(target)
        return response

    desktop = SimpleNamespace(cancel=Event(), click_element=click,
                              observe=lambda: {'elements': object() if calls else []})
    runtime = ActionRuntime(continue_once=True)
    message = run_desktop_task(runtime, desktop, 'اضغط الزر الظاهر', lambda _: None,
                               checkpoint=lambda *checkpoint: checkpoints.append(checkpoint),
                               report_outcome=outcomes.append)
    assert calls == ['button']
    assert runtime.turns == 1
    assert outcomes == ['unverified']
    assert checkpoints == [(1, 'click_element', 'pending'), (1, 'click_element', 'unknown')]
    assert 'نتيجة الإجراء غير مؤكدة' in message


def test_explicit_rejection_does_not_collect_post_actuation_evidence():
    observations = []

    def observe():
        observations.append(True)
        return {'elements': []}

    desktop = SimpleNamespace(cancel=Event(), click_element=lambda _: {'ok': False, 'error': 'stale button'},
                              observe=observe)
    checkpoints = []
    message = run_desktop_task(ActionRuntime(), desktop, 'اضغط الزر الظاهر', lambda _: None,
                               checkpoint=lambda *checkpoint: checkpoints.append(checkpoint))
    assert observations == [True]
    assert 'stale button' in message
    assert checkpoints == [(1, 'click_element', 'pending'), (1, 'click_element', 'rejected')]
