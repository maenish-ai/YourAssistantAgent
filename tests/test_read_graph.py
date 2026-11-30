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


def test_model_graph_is_strictly_validated_and_topologically_ordered():
    from yaa_lite.remote.read_graph import parse_model_graph

    nodes = parse_model_graph({
        "nodes": [
            {"key": "tabs", "tool": "tabs"},
            {"key": "files", "tool": "files", "depends_on": ["tabs"]},
            {"key": "windows", "tool": "windows"},
        ]
    })
    assert [node.key for node in nodes] == ["tabs", "files", "windows"]
    assert [node.tool for node in nodes] == [
        "list_browser_tabs", "list_files", "list_windows"
    ]


@pytest.mark.parametrize("arguments", [
    None,
    {},
    {"nodes": []},
    {"nodes": [{"key": "a", "tool": "shell"}]},
    {"nodes": [{"key": "a", "tool": "files", "arguments": {"path": "../"}}]},
    {"nodes": [{"key": "a", "tool": "tabs"}, {"key": "a", "tool": "files"}]},
    {"nodes": [{"key": "a", "tool": "tabs", "depends_on": ["b"]},
               {"key": "b", "tool": "files", "depends_on": ["a"]}]},
])
def test_model_graph_rejects_unknown_tools_extra_arguments_and_invalid_dependencies(arguments):
    from yaa_lite.remote.read_graph import parse_model_graph

    with pytest.raises(ValueError):
        parse_model_graph(arguments)


def test_read_inventory_exposes_tab_titles_and_shared_file_metadata_only():
    from yaa_lite.remote.desktop_agent import _inventory_result

    class Desktop:
        def list_browser_tabs(self):
            return {"tabs": [{"title": "Mail tab", "url": "https://private.invalid"}]}

    class Files:
        def listing(self, relative):
            assert relative == ""
            return {"entries": [
                {"name": "report.txt", "path": "private/path/report.txt", "directory": False, "size": 12},
                {"name": "archive", "path": "private/path/archive", "directory": True, "size": 0},
            ]}

    tabs = _inventory_result(Desktop(), "list_browser_tabs")
    listing = _inventory_result(Desktop(), "list_files", Files())
    assert "Mail tab" in tabs and "private.invalid" not in tabs
    assert "report.txt" in listing and "archive — مجلد" in listing
    assert "private/path" not in listing


def test_graph_output_is_bounded_even_when_read_tools_return_large_text():
    nodes = parse_graph("a:windows b:apps c:active")
    state, result = execute_graph(
        nodes, lambda _tool: "x" * 4000, lambda *_: None, lambda *_: None,
        permitted=lambda: True, cancelled=lambda: False,
    )
    assert state == "done"
    assert len(result) <= 6000
