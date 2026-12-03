from threading import Event
from types import SimpleNamespace

import pytest

from yaa_lite.remote.desktop_agent import run_desktop_task
from yaa_lite.remote.desktop_intent import INVENTORY_MAX_STEPS, direct_task, inventory_plan, is_desktop_request


WINDOWS = 'شو النوافذ اللي فاتحة هسه عاللابتوب'
APPS = 'شو البرامج اللي مسطبة عالويندوز هسا'


def test_spoken_inventory_preserves_order_and_explicitly_repeated_reads():
    instruction = f'{WINDOWS}، ومن بعدين {APPS} وبعدها {WINDOWS}'
    assert is_desktop_request(instruction)
    assert inventory_plan(instruction) == ('list_windows', 'list_applications', 'list_windows')
    assert direct_task(instruction) is None


@pytest.mark.parametrize('tail', ['سكّر كل النوافذ', 'لا تورجيني النوافذ', 'ورجيني النوافذ إذا معي وقت'])
def test_partially_recognized_inventory_stays_out_of_the_read_only_shortcut(tail):
    instruction = f'{WINDOWS} وبعدين {APPS} وبعدها {tail}'
    assert inventory_plan(instruction) == ()
    assert direct_task(instruction) is None


def test_inventory_rejects_oversized_plan_without_dropping_the_tail():
    assert len(inventory_plan(' وبعدها '.join([WINDOWS] * INVENTORY_MAX_STEPS))) == INVENTORY_MAX_STEPS
    assert inventory_plan(' وبعدها '.join([WINDOWS] * (INVENTORY_MAX_STEPS + 1))) == ()


def test_spoken_inventory_dispatches_each_recognized_tool_without_a_model():
    calls = []
    checkpoints = []

    def windows():
        calls.append('windows')
        return {'windows': []}

    def applications():
        calls.append('apps')
        return {'applications': []}

    desktop = SimpleNamespace(cancel=Event(), list_windows=windows, list_applications=applications)
    state = []
    run_desktop_task(None, desktop, f'{WINDOWS} وبعدها {APPS} وبعدها {WINDOWS}', lambda _: None,
                     checkpoint=lambda *entry: checkpoints.append(entry), report_outcome=state.append)
    assert calls == ['windows', 'apps', 'windows']
    assert state == ['done']
    assert [entry for entry in checkpoints if entry[2] == 'returned'] == [
        (1, 'list_windows', 'returned'),
        (2, 'list_applications', 'returned'),
        (3, 'list_windows', 'returned'),
    ]
