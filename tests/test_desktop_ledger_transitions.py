import pytest

from yaa_lite.storage.db import ChatDB


@pytest.mark.parametrize("terminal", ["returned", "rejected", "unknown", "skipped"])
def test_delayed_checkpoint_cannot_overwrite_terminal_evidence(tmp_path, terminal):
    path = tmp_path / "assistant.sqlite3"
    db = ChatDB(path)
    session = db.create_session("hammer")
    run = db.start_desktop_run(session)
    db.checkpoint_desktop_step(run, 1, "window_action", "pending")
    db.checkpoint_desktop_step(run, 1, "window_action", terminal)

    reopened = ChatDB(path)
    reopened.checkpoint_desktop_step(run, 1, "window_action", "pending")
    reopened.checkpoint_desktop_step(run, 1, "window_action", "returned")
    assert reopened.get_desktop_run(session, run)["steps"] == [
        {"step": 1, "tool": "window_action", "state": terminal},
    ]


def test_inventory_checkpoint_must_match_a_reviewed_ordinal_and_tool(tmp_path):
    db = ChatDB(tmp_path / "assistant.sqlite3")
    session = db.create_session("hammer")
    run = db.start_desktop_run(session, inventory=("list_windows", "list_applications"))

    db.checkpoint_desktop_step(run, 1, "list_applications", "returned")
    db.checkpoint_desktop_step(run, 3, "list_windows", "pending")
    assert db.get_desktop_run(session, run)["steps"] == [
        {"step": 1, "tool": "list_windows", "state": "planned"},
        {"step": 2, "tool": "list_applications", "state": "planned"},
    ]

    db.checkpoint_desktop_step(run, 1, "list_windows", "pending")
    db.checkpoint_desktop_step(run, 1, "list_windows", "returned")
    db.checkpoint_desktop_step(run, 2, "list_applications", "pending")
    db.checkpoint_desktop_step(run, 2, "list_applications", "skipped")
    assert db.get_desktop_run(session, run)["steps"] == [
        {"step": 1, "tool": "list_windows", "state": "returned"},
        {"step": 2, "tool": "list_applications", "state": "skipped"},
    ]


def test_general_ledger_rejects_mismatched_tool_on_a_pending_ordinal(tmp_path):
    db = ChatDB(tmp_path / "assistant.sqlite3")
    session = db.create_session("hammer")
    run = db.start_desktop_run(session)
    db.checkpoint_desktop_step(run, 1, "recycle_file", "pending")

    db.checkpoint_desktop_step(run, 1, "restore_file", "returned")
    assert db.get_desktop_run(session, run)["steps"] == [
        {"step": 1, "tool": "recycle_file", "state": "pending"},
    ]
    db.checkpoint_desktop_step(run, 1, "recycle_file", "unknown")
    assert db.get_desktop_run(session, run)["steps"] == [
        {"step": 1, "tool": "recycle_file", "state": "unknown"},
    ]


def test_unresolved_mutating_step_blocks_later_writes_but_not_read_observations(tmp_path):
    db = ChatDB(tmp_path / "assistant.sqlite3")
    session = db.create_session("hammer")

    read_run = db.start_desktop_run(session)
    db.checkpoint_desktop_step(read_run, 1, "list_windows", "pending")
    assert db.unresolved_desktop_mutation(session) is None
    db.checkpoint_desktop_step(read_run, 1, "list_windows", "returned")
    db.finish_desktop_run(read_run, "done")

    write_run = db.start_desktop_run(session)
    db.checkpoint_desktop_step(write_run, 1, "copy_file", "pending")
    assert db.unresolved_desktop_mutation(session) == {
        "run_id": write_run, "step": 1, "tool": "copy_file", "state": "pending",
    }

    reopened = ChatDB(tmp_path / "assistant.sqlite3")
    reopened.checkpoint_desktop_step(write_run, 1, "copy_file", "unknown")
    assert reopened.unresolved_desktop_mutation(session)["state"] == "unknown"

    assert reopened.resolve_desktop_step(session, write_run, 1, "completed") is True
    assert reopened.unresolved_desktop_mutation(session) is None


def test_unresolved_mutation_query_ignores_other_sessions(tmp_path):
    db = ChatDB(tmp_path / "assistant.sqlite3")
    first = db.create_session("hammer")
    second = db.create_session("hammer")
    run = db.start_desktop_run(first)
    db.checkpoint_desktop_step(run, 1, "move_file", "unknown")
    assert db.unresolved_desktop_mutation(second) is None


def test_owner_reconciliation_resolves_only_pending_mutations_and_never_replays_them(tmp_path):
    db = ChatDB(tmp_path / "assistant.sqlite3")
    session = db.create_session("hammer")

    run = db.start_desktop_run(session)
    db.checkpoint_desktop_step(run, 1, "move_file", "pending")
    assert db.resolve_desktop_step(session, run, 1, "completed") is True
    assert db.unresolved_desktop_mutation(session) is None
    assert db.get_desktop_run(session, run)["steps"][0]["state"] == "returned"
    assert db.resolve_desktop_step(session, run, 1, "not_done") is False

    read_run = db.start_desktop_run(session)
    db.checkpoint_desktop_step(read_run, 1, "list_windows", "unknown")
    assert db.resolve_desktop_step(session, read_run, 1, "completed") is False


def test_owner_can_reconcile_unknown_mutation_as_not_done_without_executing_it(tmp_path):
    db = ChatDB(tmp_path / "assistant.sqlite3")
    session = db.create_session("hammer")
    run = db.start_desktop_run(session)
    db.checkpoint_desktop_step(run, 1, "create_folder", "unknown")

    assert db.resolve_desktop_step(session, run, 1, "not_done") is True
    stored = db.get_desktop_run(session, run)
    assert stored["steps"][0]["state"] == "rejected"
    assert db.unresolved_desktop_mutation(session) is None


def test_pending_general_mutation_cannot_be_claimed_again_after_reload(tmp_path):
    path = tmp_path / 'ledger.db'
    db = ChatDB(path)
    session = db.create_session('hammer')
    run = db.start_desktop_run(session)
    assert db.checkpoint_desktop_step(run, 1, 'open_url', 'pending')
    reopened = ChatDB(path)
    assert not reopened.checkpoint_desktop_step(run, 1, 'open_url', 'pending')
    assert reopened.unresolved_desktop_mutation(session)['state'] == 'pending'
    assert db.checkpoint_desktop_step(run, 1, 'open_url', 'returned')


def test_competing_general_runs_cannot_both_claim_mutations(tmp_path):
    path = tmp_path / 'ledger.db'
    db = ChatDB(path)
    session = db.create_session('hammer')
    first = db.start_desktop_run(session)
    second = db.start_desktop_run(session)
    other = ChatDB(path)
    assert not db.unresolved_desktop_mutation(session)
    assert not other.unresolved_desktop_mutation(session)
    assert db.checkpoint_desktop_step(first, 1, 'open_url', 'pending')
    assert not other.checkpoint_desktop_step(second, 1, 'recycle_file', 'pending')
    assert other.checkpoint_desktop_step(second, 2, 'list_windows', 'pending')
    assert db.checkpoint_desktop_step(first, 1, 'open_url', 'unknown')
    assert not other.checkpoint_desktop_step(second, 1, 'recycle_file', 'pending')
    assert db.resolve_desktop_step(session, first, 1, 'completed')
    assert other.checkpoint_desktop_step(second, 1, 'recycle_file', 'pending')


def test_simultaneous_mutations_have_one_durable_winner(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    path = tmp_path / 'ledger.db'
    stores = [ChatDB(path), ChatDB(path)]
    session = stores[0].create_session('hammer')
    runs = [store.start_desktop_run(session) for store in stores]
    barrier = Barrier(2, timeout=10)

    def claim(i):
        barrier.wait()
        return stores[i].checkpoint_desktop_step(runs[i], 1, 'window_action', 'pending')

    with ThreadPoolExecutor(max_workers=2) as pool:
        claimed = list(pool.map(claim, [0, 1]))
    assert sum(claimed) == 1
    reopened = ChatDB(path)
    assert reopened.unresolved_desktop_mutation(session)['run_id'] == runs[claimed.index(True)]
    assert reopened.get_desktop_run(session, runs[claimed.index(False)])['steps'] == []
