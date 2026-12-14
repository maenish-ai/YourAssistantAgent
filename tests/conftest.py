"""Release UI tests own independent Tcl interpreters; finalize them on their thread."""
import gc
import threading
import pytest


@pytest.fixture(autouse=True)
def collect_ui_cycles_on_test_thread():
    # A later HTTP/browser worker must not become the GC thread that disposes a
    # destroyed Tcl interpreter from an earlier UI test (Tcl aborts on that).
    if threading.current_thread() is threading.main_thread():gc.collect()
    yield
    if threading.current_thread() is threading.main_thread():gc.collect()


@pytest.fixture
def goal_bound_context(tmp_path):
    from yaa_lite.agent.task_contract import branch_goal_sha256, goal_contract_for_steps
    from yaa_lite.security.manager import SecurityManager
    from yaa_lite.storage import branch_receipt_store as store
    from yaa_lite.storage.db import ChatDB

    security = SecurityManager(tmp_path / 'security')
    security.setup('synthetic goal store password')
    db = ChatDB(tmp_path / 'assistant.sqlite3', memory_security=security)
    raw = {'steps': [
        dict(id='a', tool='app_status', arguments={}, depends_on=[]),
        dict(id='b', tool='app_status', arguments={}, depends_on=['a'],
             when={'step_outcome': {'step_id': 'a', 'equals': 'returned'}}),
    ]}
    goal = goal_contract_for_steps('Private goal', ('b',), constraints=('read only',))
    sid = db.create_session('hammer')
    preview = store.stage_branch_preview(db, raw, session_id=sid, goal=goal)
    assert preview and preview['goal_sha256'] == branch_goal_sha256(raw, goal)
    args = dict(session_id=sid, approved_sha256=preview['plan_sha256'], goal=goal,
                approved_goal_sha256=preview['goal_sha256'])
    yield db, raw, preview, args
    db.close()


def pytest_exception_interact(node, call, report):
    """Expose locations only when CI log downloads are unavailable."""
    import os
    import re
    import sys
    from pathlib import Path

    if os.getenv('GITHUB_ACTIONS') != 'true':
        return
    entry = call.excinfo.traceback[-1]
    filename = Path(str(entry.path)).name
    name = node.name.split('[', 1)[0]
    kind = call.excinfo.typename
    if all(re.fullmatch(r'[A-Za-z0-9_.-]+', value) for value in (filename, name, kind)):
        print(f'\n::error::{name} {kind} {filename} line {entry.lineno + 1}', file=sys.__stdout__, flush=True)
