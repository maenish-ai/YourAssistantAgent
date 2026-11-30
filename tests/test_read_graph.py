import pytest

from yaa_lite.remote.read_graph import (ReadNode, decode_graph, encode_graph, execute_graph,
                                       parse_graph, remaining_graph)
from yaa_lite.storage.db import ChatDB


@pytest.mark.parametrize("spec", [
    "", "a:windows a:apps", "a:windows:b", "a:windows:a",
    "a:windows:b b:apps:a", "a:delete", "a:windows:","a:windows b:apps:a,a",
    "a:windows b:apps c:active d:windows e:apps f:active g:windows h:apps i:active",
])
def test_invalid_graph_rejected(spec):
    with pytest.raises(ValueError):
        parse_graph(spec)


def test_graph_orders_forward_dependencies_and_survives_round_trip():
    nodes = parse_graph("c:active:a,b a:windows b:apps")
    assert [n.key for n in nodes] == ["a", "b", "c"]
    assert decode_graph(encode_graph(nodes)) == nodes


def test_independent_branch_runs_when_dependency_fails():
    nodes = parse_graph("a:windows b:apps:a c:active")
    calls, ledger = [], []
    def read(tool):
        calls.append(tool)
        if tool == "list_windows":
            raise RuntimeError("simulated")
        return "ok"
    state, _ = execute_graph(nodes, read, lambda *_: None, lambda *args: ledger.append(args),
                             permitted=lambda: True, cancelled=lambda: False)
    assert state == "failed"
    assert calls == ["list_windows", "observe_desktop"]
    assert ledger == [(1, "list_windows", "pending"), (1, "list_windows", "rejected"),
                      (2, "list_applications", "skipped"),
                      (3, "observe_desktop", "pending"), (3, "observe_desktop", "returned")]


def test_graph_stops_on_revocation_during_read_without_disclosing_result():
    nodes = parse_graph("a:windows b:apps")
    enabled = [True]
    ledger = []
    def read(tool):
        enabled[0] = False
        return "sensitive-sample"
    state, result = execute_graph(nodes, read, lambda *_: None, lambda *args: ledger.append(args),
                                  permitted=lambda: enabled[0], cancelled=lambda: False)
    assert state == "stopped" and "sensitive-sample" not in result
    assert ledger[-1] == (2, "list_applications", "skipped")


def test_graph_resume_does_not_repeat_completed_independent_branch(tmp_path):
    db = ChatDB(tmp_path / "test.sqlite3")
    session = db.create_session("hammer")
    other = db.create_session("hammer")
    nodes = parse_graph("a:windows b:apps:a c:active")
    run = db.start_read_graph_run(session, nodes)
    db.checkpoint_desktop_step(run, 1, "list_windows", "rejected")
    db.checkpoint_desktop_step(run, 2, "list_applications", "skipped")
    db.checkpoint_desktop_step(run, 3, "observe_desktop", "returned")
    db.finish_desktop_run(run, "failed")
    reopened = ChatDB(db.path)
    old = reopened.get_desktop_run(session, run)
    remaining = remaining_graph(decode_graph(old["graph_json"]), old["steps"])
    assert remaining == nodes[:2]
    assert reopened.start_read_graph_run(other, remaining, source_run_id=run) is None
    assert reopened.start_read_graph_run(session, nodes, source_run_id=run) is None
    child = reopened.start_read_graph_run(session, remaining, source_run_id=run)
    assert child is not None
    assert reopened.start_read_graph_run(session, remaining, source_run_id=run) is None
    assert reopened.get_desktop_run(session, child)["source_run_id"] == run
    assert reopened.get_desktop_run(session, run)["steps"] == old["steps"]


def test_graph_command_requires_review_and_recovers_only_unfinished_nodes(conversation, monkeypatch):
    assistant = conversation.assistant
    conversation.settings.remote_desktop_enabled = True
    conversation.settings.remote_ai_enabled = True
    calls = []
    def windows():
        calls.append("windows")
        return {"ok": False}
    monkeypatch.setattr(assistant.desktop, "list_windows", windows)
    monkeypatch.setattr(assistant.desktop, "list_applications", lambda: calls.append("apps") or {"applications": []})
    monkeypatch.setattr(assistant.desktop, "observe", lambda: calls.append("active") or {"elements": []})
    assistant.text("/read_graph a:windows b:apps:a c:active")
    assert not calls and assistant._approval.kind == "run_read_graph"
    assistant.callback("approve:" + assistant._approval.token)
    assert calls == ["windows", "active"]
    run = conversation.db.latest_desktop_run(assistant.session_id)
    assert run["state"] == "failed"
    assert [step["state"] for step in run["steps"]] == ["rejected", "skipped", "returned"]
    monkeypatch.setattr(assistant.desktop, "list_windows", lambda: calls.append("windows") or {"windows": []})
    assistant.text("/resume_graph " + str(run["id"]))
    assert calls == ["windows", "active"]
    assistant.callback("approve:" + assistant._approval.token)
    assert calls == ["windows", "active", "windows", "apps"]
    assert conversation.db.latest_desktop_run(assistant.session_id)["state"] == "done"
