from threading import Event
from types import SimpleNamespace

from yaa_lite.remote.desktop_agent import run_desktop_task


def test_planner_budget_does_not_report_that_the_task_is_done():
    desktop = SimpleNamespace(cancel=Event(), observe=lambda: {'elements': []},
                              list_windows=lambda: {'windows': []})
    runtime = SimpleNamespace(native_turn=lambda *_args, **_options: {
        'tool_calls': [{'id': 'read', 'name': 'list_windows', 'arguments': {}}],
    })
    outcomes = []
    checkpoints = []

    text = run_desktop_task(runtime, desktop, 'افحص حالة الجهاز', lambda _: None, max_steps=1,
                            report_outcome=outcomes.append, checkpoint=lambda *entry: checkpoints.append(entry))

    assert 'حد الخطوات' in text
    assert outcomes == ['unverified']
    assert checkpoints[-1] == (1, 'list_windows', 'returned')


def test_stop_while_model_is_thinking_discards_late_summary():
    desktop = SimpleNamespace(cancel=Event(), observe=lambda: {'elements': []},
                              list_windows=lambda: {'windows': []})
    turns = 0

    def reply(*_args, **_options):
        nonlocal turns
        turns += 1
        if turns == 1:
            return {'tool_calls': [{'id': 'read', 'name': 'list_windows', 'arguments': {}}]}
        desktop.cancel.set()
        return {'content': 'late result with private content'}

    outcomes = []
    text = run_desktop_task(SimpleNamespace(native_turn=reply), desktop, 'افحص حالة الجهاز', lambda _: None,
                            report_outcome=outcomes.append)
    assert turns == 2
    assert outcomes == ['stopped']
    assert 'late result' not in text
