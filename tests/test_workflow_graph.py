import json

import pytest

from yaa_lite.agent.workflow_graph import (
    WorkflowNode, decode_workflow_resume_payload, encode_workflow_graph,
    encode_workflow_resume_payload, execute_mixed_workflow_graph,
    parse_workflow_graph, planner_tool_schema, remaining_workflow_graph,
    validate_workflow_graph,
)


def _mixed_nodes():
    return parse_workflow_graph({"nodes": [
        {"key": "copy", "kind": "file_write", "tool": "copy_file",
         "arguments": {"source": "report.txt", "destination_from": "folder"},
         "depends_on": ["inventory", "folder"]},
        {"key": "inventory", "kind": "read", "tool": "windows", "arguments": {}},
        {"key": "folder", "kind": "file_write", "tool": "create_folder",
         "arguments": {"parent": "", "name": "archive"}},
    ]})


def test_nested_mixed_groups_flatten_to_one_barriered_dag():
    nodes = parse_workflow_graph({"nodes": [
        {"key": "prep", "kind": "group", "steps": [
            {"key": "win", "kind": "read", "tool": "windows", "arguments": {}},
            {"key": "apps", "kind": "read", "tool": "apps", "arguments": {}},
        ]},
        {"key": "work", "kind": "group", "depends_on": ["prep"], "steps": [
            {"key": "fldr", "kind": "file_write", "tool": "create_folder",
             "arguments": {"parent": "", "name": "archive"}},
            {"key": "copy", "kind": "file_write", "tool": "copy_file",
             "arguments": {"source": "report.txt", "destination_from": "fldr"},
             "depends_on": ["fldr"]},
        ]},
    ]})

    by_key = {node.key: node for node in nodes}
    assert list(by_key) == ["prep_win", "prep_apps", "work_fldr", "work_copy"]
    assert set(by_key["work_fldr"].dependencies) == {"prep_win", "prep_apps"}
    assert by_key["work_copy"].dependencies == ("work_fldr",)
    assert by_key["work_copy"].arguments["destination_from"] == "work_fldr"


def test_nested_mixed_groups_support_one_nested_subplan_level():
    nodes = parse_workflow_graph({"nodes": [
        {"key": "prep", "kind": "group", "steps": [
            {"key": "win", "kind": "read", "tool": "windows", "arguments": {}},
            {"key": "file", "kind": "group", "depends_on": ["win"], "steps": [
                {"key": "inv", "kind": "read", "tool": "files", "arguments": {}},
            ]},
        ]},
    ]})
    assert [node.key for node in nodes] == ["prep_win", "prep_file_inv"]
    assert nodes[1].dependencies == ("prep_win",)


@pytest.mark.parametrize("nodes", [
    [{"key": "prep", "kind": "group", "steps": []}],
    [{"key": "prep", "kind": "group", "steps": [
        {"key": "a", "kind": "read", "tool": "windows", "arguments": {}, "depends_on": ["missing"]},
    ]}],
    [{"key": "prep", "kind": "group", "steps": [
        {"key": "a", "kind": "read", "tool": "windows", "arguments": {}, "depends_on": ["b"]},
        {"key": "b", "kind": "read", "tool": "apps", "arguments": {}, "depends_on": ["a"]},
    ]}],
    [{"key": "prep", "kind": "group", "steps": [
        {"key": "sub", "kind": "group", "steps": [
            {"key": "deep", "kind": "group", "steps": [
                {"key": "read", "kind": "read", "tool": "windows", "arguments": {}},
            ]},
        ]},
    ]}],
    [{"key": "prep", "kind": "group", "steps": [
        {"key": "bad", "kind": [], "tool": "windows", "arguments": {}},
    ]}],
])
def test_invalid_nested_mixed_groups_fail_closed(nodes):
    with pytest.raises(ValueError):
        parse_workflow_graph({"nodes": nodes})


def test_nested_group_typed_reference_cannot_escape_its_scope():
    with pytest.raises(ValueError, match="sibling file-write"):
        parse_workflow_graph({"nodes": [
            {"key": "prep", "kind": "group", "steps": [
                {"key": "fldr", "kind": "file_write", "tool": "create_folder",
                 "arguments": {"parent": "", "name": "archive"}},
            ]},
            {"key": "work", "kind": "group", "depends_on": ["prep"], "steps": [
                {"key": "copy", "kind": "file_write", "tool": "copy_file",
                 "arguments": {"source": "report.txt", "destination_from": "fldr"}},
            ]},
        ]})


def test_mixed_graph_orders_read_gate_and_typed_file_outputs():
    nodes = _mixed_nodes()
    assert [node.key for node in nodes] == ["inventory", "folder", "copy"]
    assert nodes[-1].dependencies == ("inventory", "folder")


def test_read_result_is_opaque_and_cannot_be_used_as_a_file_path():
    with pytest.raises(ValueError, match="file-write dependency"):
        parse_workflow_graph({"nodes": [
            {"key": "read", "kind": "read", "tool": "files", "arguments": {}},
            {"key": "copy", "kind": "file_write", "tool": "copy_file",
             "arguments": {"source": "report.txt", "destination_from": "read"},
             "depends_on": ["read"]},
        ]})


def test_typed_reference_must_be_declared_and_have_compatible_output_type():
    with pytest.raises(ValueError):
        parse_workflow_graph({"nodes": [
            {"key": "folder", "kind": "file_write", "tool": "create_folder",
             "arguments": {"parent": "", "name": "archive"}},
            {"key": "copy", "kind": "file_write", "tool": "copy_file",
             "arguments": {"source": "report.txt", "destination_from": "folder"}},
        ]})
    with pytest.raises(ValueError, match="incompatible output type"):
        parse_workflow_graph({"nodes": [
            {"key": "file", "kind": "file_write", "tool": "copy_file",
             "arguments": {"source": "report.txt", "destination_folder": ""}},
            {"key": "folder", "kind": "file_write", "tool": "create_folder",
             "arguments": {"parent_from": "file", "name": "archive"}, "depends_on": ["file"]},
        ]})


@pytest.mark.parametrize("reference", [
    [],
    {"key": "folder"},
])
def test_unhashable_typed_references_fail_closed_with_value_error(reference):
    with pytest.raises(ValueError, match="Typed file references must name a file-write dependency"):
        parse_workflow_graph({"nodes": [
            {"key": "copy", "kind": "file_write", "tool": "copy_file",
             "arguments": {"source": "report.txt", "destination_from": reference}},
        ]})


def test_mixed_graph_metadata_excludes_paths_and_arguments():
    nodes = _mixed_nodes()
    metadata = encode_workflow_graph(nodes)
    assert "report.txt" not in metadata
    assert "archive" not in metadata
    decoded = json.loads(metadata)
    assert [item["key"] for item in decoded] == ["inventory", "folder", "copy"]
    assert all(set(item) == {"key", "kind", "tool", "dependencies"} for item in decoded)


def test_mixed_resume_payload_round_trips_typed_evidence():
    nodes = _mixed_nodes()
    evidence = {
        "folder": {"kind": "directory", "device": 1, "inode": 2},
        "copy": {"kind": "file", "size": 12, "sha256": "a" * 64},
    }
    encoded = encode_workflow_resume_payload(nodes, evidence)
    decoded_nodes, decoded_evidence = decode_workflow_resume_payload(encoded)
    assert decoded_nodes == nodes
    assert decoded_evidence == evidence


@pytest.mark.parametrize("key,evidence", [
    ("folder", {"kind": "file", "size": 12, "sha256": "a" * 64}),
    ("copy", {"kind": "directory", "device": 1, "inode": 2}),
    ("inventory", {"kind": "directory", "device": 1, "inode": 2}),
])
def test_mixed_resume_payload_rejects_wrong_evidence_type(key, evidence):
    with pytest.raises(ValueError):
        encode_workflow_resume_payload(_mixed_nodes(), {key: evidence})


def test_mixed_resume_payload_rejects_tampered_or_unknown_node():
    nodes = _mixed_nodes()
    payload = json.loads(encode_workflow_resume_payload(nodes))
    payload["nodes"][1]["tool"] = "shell"
    with pytest.raises(ValueError, match="Invalid encrypted mixed workflow resume payload"):
        decode_workflow_resume_payload(json.dumps(payload))


@pytest.mark.parametrize("nodes", [None, {}, "invalid"])
def test_mixed_graph_validator_rejects_non_sequences(nodes):
    with pytest.raises(ValueError):
        validate_workflow_graph(nodes)


@pytest.mark.parametrize("payload", [
    None,
    {},
    {"nodes": []},
    {"nodes": [{"key": "a", "kind": "read", "tool": "shell", "arguments": {}}]},
    {"nodes": [{"key": "a", "kind": "read", "tool": "windows", "arguments": {"path": "x"}}]},
    {"nodes": [{"key": "a", "kind": "file_write", "tool": "delete_file", "arguments": {}}]},
    {"nodes": [{"key": "a", "kind": "read", "tool": "windows", "arguments": {}, "depends_on": ["b"]}]},
    {"nodes": [
        {"key": "a", "kind": "read", "tool": "windows", "arguments": {}, "depends_on": ["b"]},
        {"key": "b", "kind": "read", "tool": "apps", "arguments": {}, "depends_on": ["a"]},
    ]},
    {"nodes": [{"key": "a", "kind": "read", "tool": "windows", "arguments": {}, "extra": True}]},
])
def test_invalid_mixed_workflow_proposals_fail_closed(payload):
    with pytest.raises(ValueError):
        parse_workflow_graph(payload)


def test_workflow_schema_exposes_only_bounded_tools_and_no_execution_controls():
    schema = planner_tool_schema()["function"]
    assert schema["name"] == "prepare_mixed_workflow"
    item = schema["parameters"]["properties"]["nodes"]["items"]
    flat_node, group = item["anyOf"]
    assert flat_node["properties"]["kind"]["enum"] == ["read", "file_write"]
    assert group["properties"]["kind"]["enum"] == ["group"]
    assert "steps" in group["properties"]
    assert "shell" not in flat_node["properties"]["tool"]["enum"]
    assert "delete" not in flat_node["properties"]["tool"]["enum"]


def test_remaining_mixed_graph_skips_completed_read_and_write_and_resolves_file_output(tmp_path):
    from yaa_lite.remote.file_action_graph import capture_output_evidence
    from yaa_lite.remote.files import RemoteFiles

    root = tmp_path / "shared"
    root.mkdir()
    (root / "archive").mkdir()
    files = RemoteFiles(root)
    nodes = _mixed_nodes()
    folder = next(node for node in nodes if node.key == "folder")
    evidence = {"folder": capture_output_evidence(files, folder, "archive")}
    steps = [
        {"step": 1, "tool": "list_windows", "state": "returned"},
        {"step": 2, "tool": "create_folder", "state": "returned"},
        {"step": 3, "tool": "copy_file", "state": "planned"},
    ]

    remaining = remaining_workflow_graph(nodes, steps, files, evidence)

    assert [node.key for node in remaining] == ["inventory", "copy"]
    assert remaining[0].kind == "read"
    assert remaining[1].arguments["destination_folder"] == "archive"
    assert "destination_from" not in remaining[1].arguments
    assert remaining[1].dependencies == ("inventory",)


def test_remaining_mixed_graph_retries_reads_but_preserves_read_gates():
    nodes = _mixed_nodes()
    steps = [
        {"step": 1, "tool": "list_windows", "state": "pending"},
        {"step": 2, "tool": "create_folder", "state": "planned"},
        {"step": 3, "tool": "copy_file", "state": "planned"},
    ]

    remaining = remaining_workflow_graph(nodes, steps)

    assert [node.key for node in remaining] == ["inventory", "folder", "copy"]
    assert remaining[0].kind == "read"
    assert remaining[2].dependencies == ("inventory", "folder")


@pytest.mark.parametrize("state", ["pending", "unknown"])
def test_remaining_mixed_graph_refuses_uncertain_writes(state):
    nodes = _mixed_nodes()
    steps = [
        {"step": 1, "tool": "list_windows", "state": "returned"},
        {"step": 2, "tool": "create_folder", "state": state},
        {"step": 3, "tool": "copy_file", "state": "planned"},
    ]
    with pytest.raises(ValueError, match="reconciled"):
        remaining_workflow_graph(nodes, steps)


def test_remaining_mixed_graph_rejects_returned_step_with_unfinished_read_dependency():
    nodes = _mixed_nodes()
    steps = [
        {"step": 1, "tool": "list_windows", "state": "pending"},
        {"step": 2, "tool": "create_folder", "state": "returned"},
        {"step": 3, "tool": "copy_file", "state": "returned"},
    ]
    with pytest.raises(ValueError, match="completed dependency"):
        remaining_workflow_graph(nodes, steps)


def test_remaining_read_only_workflow_rechecks_completed_observations_after_interruption():
    nodes = parse_workflow_graph({"nodes": [
        {"key": "inventory", "kind": "read", "tool": "windows", "arguments": {}},
    ]})
    steps = [{"step": 1, "tool": "list_windows", "state": "returned"}]
    remaining = remaining_workflow_graph(nodes, steps)
    assert len(remaining) == 1
    assert remaining[0].key == "inventory"



def test_execute_mixed_workflow_graph_runs_read_then_writes_and_records_evidence(tmp_path):
    from yaa_lite.remote.files import RemoteFiles

    root = tmp_path / "shared"
    root.mkdir()
    (root / "report.txt").write_text("owner-approved source", encoding="utf-8")
    files = RemoteFiles(root)
    nodes = _mixed_nodes()
    reads, published, checkpoints, recorded = [], [], [], []

    state, result = execute_mixed_workflow_graph(
        nodes, files,
        lambda tool: reads.append(tool) or "two windows observed",
        lambda ordinal, node: published.append((ordinal, node.key)),
        lambda ordinal, tool, status: checkpoints.append((ordinal, tool, status)) or True,
        permitted=lambda: True,
        cancelled=lambda: False,
        record_result=lambda ordinal, tool, evidence: recorded.append((ordinal, tool, evidence)) or True,
    )

    assert state == "done"
    assert reads == ["list_windows"]
    assert published == [(1, "inventory"), (2, "folder"), (3, "copy")]
    assert checkpoints == [
        (1, "list_windows", "pending"),
        (1, "list_windows", "returned"),
        (2, "create_folder", "pending"),
        (3, "copy_file", "pending"),
    ]
    assert [item[:2] for item in recorded] == [(2, "create_folder"), (3, "copy_file")]
    assert recorded[0][2]["kind"] == "directory"
    assert recorded[1][2]["kind"] == "file"
    assert (root / "archive" / "report.txt").read_text(encoding="utf-8") == "owner-approved source"
    assert "two windows observed" in result


def test_execute_mixed_workflow_graph_blocks_only_steps_depending_on_failed_read(tmp_path):
    from yaa_lite.remote.files import RemoteFiles

    root = tmp_path / "shared"
    root.mkdir()
    (root / "report.txt").write_text("source", encoding="utf-8")
    files = RemoteFiles(root)
    nodes = parse_workflow_graph({"nodes": [
        {"key": "copy", "kind": "file_write", "tool": "copy_file",
         "arguments": {"source": "report.txt", "destination_from": "folder"},
         "depends_on": ["folder", "tabs"]},
        {"key": "windows", "kind": "read", "tool": "windows", "arguments": {}},
        {"key": "tabs", "kind": "read", "tool": "tabs", "arguments": {}},
        {"key": "folder", "kind": "file_write", "tool": "create_folder",
         "arguments": {"parent": "", "name": "archive"}, "depends_on": ["windows"]},
    ]})
    calls, checkpoints = [], []

    def read(tool):
        calls.append(tool)
        if tool == "list_windows":
            raise RuntimeError("synthetic read failure")
        return "tabs observed"

    state, _ = execute_mixed_workflow_graph(
        nodes, files, read, lambda *_: None,
        lambda ordinal, tool, status: checkpoints.append((ordinal, tool, status)) or True,
        permitted=lambda: True, cancelled=lambda: False,
        record_result=lambda *_: True,
    )

    assert state == "failed"
    assert calls == ["list_windows", "list_browser_tabs"]
    assert not (root / "archive").exists()
    assert not (root / "archive" / "report.txt").exists()
    assert (1, "list_windows", "rejected") in checkpoints
    assert (3, "create_folder", "skipped") in checkpoints
    assert (4, "copy_file", "skipped") in checkpoints


def test_execute_mixed_workflow_graph_stops_on_uncertain_write_without_replaying_dependents(tmp_path):
    from yaa_lite.remote.desktop import AmbiguousDesktopAction
    from yaa_lite.remote.files import RemoteFiles

    root = tmp_path / "shared"
    root.mkdir()
    (root / "report.txt").write_text("source", encoding="utf-8")
    files = RemoteFiles(root)
    nodes = _mixed_nodes()
    checkpoints, recorded = [], []

    def ambiguous_create(parent, name):
        (root / name).mkdir()
        raise AmbiguousDesktopAction("synthetic post-write uncertainty")

    files.create_folder = ambiguous_create
    state, result = execute_mixed_workflow_graph(
        nodes, files, lambda _tool: "read completed", lambda *_: None,
        lambda ordinal, tool, status: checkpoints.append((ordinal, tool, status)) or True,
        permitted=lambda: True, cancelled=lambda: False,
        record_result=lambda *args: recorded.append(args) or True,
    )

    assert state == "unverified"
    assert (root / "archive").is_dir()
    assert not (root / "archive" / "report.txt").exists()
    assert (2, "create_folder", "unknown") in checkpoints
    assert (3, "copy_file", "skipped") in checkpoints
    assert recorded == []
    assert "غير مؤكدة" in result


def test_execute_mixed_workflow_graph_never_dispatches_when_prewrite_checkpoint_fails(tmp_path):
    from yaa_lite.remote.files import RemoteFiles

    root = tmp_path / "shared"
    root.mkdir()
    (root / "report.txt").write_text("source", encoding="utf-8")
    files = RemoteFiles(root)
    nodes = _mixed_nodes()
    calls = []

    state, _ = execute_mixed_workflow_graph(
        nodes, files, lambda _tool: "read completed", lambda *_: None,
        lambda ordinal, tool, status: not (ordinal == 2 and status == "pending"),
        permitted=lambda: True, cancelled=lambda: False,
        record_result=lambda *args: calls.append(args) or True,
    )

    assert state == "unverified"
    assert not (root / "archive").exists()
    assert calls == []




def test_mixed_workflow_stops_copy_before_atomic_publish(tmp_path):
    from yaa_lite.remote.files import RemoteFiles

    root = tmp_path / "shared"
    root.mkdir()
    (root / "source.txt").write_bytes(b"x" * 131072)
    (root / "out").mkdir()
    files = RemoteFiles(root)
    nodes = parse_workflow_graph({"nodes": [
        {"key": "copy", "kind": "file_write", "tool": "copy_file",
         "arguments": {"source": "source.txt", "destination_folder": "out"}},
    ]})
    calls = [0]
    checkpoints = []

    def cancelled():
        calls[0] += 1
        return calls[0] >= 4

    state, _ = execute_mixed_workflow_graph(
        nodes, files, lambda *_: "", lambda *_: None,
        lambda ordinal, tool, status: checkpoints.append((ordinal, tool, status)) or True,
        permitted=lambda: True, cancelled=cancelled, record_result=lambda *_: True,
    )

    assert state == "stopped"
    assert (root / "source.txt").is_file()
    assert not (root / "out" / "source.txt").exists()
    assert not list((root / "out").glob(".yaa-upload-*"))
    assert checkpoints == [(1, "copy_file", "pending"), (1, "copy_file", "rejected")]


def test_mixed_workflow_stop_during_output_hash_keeps_write_unverified(tmp_path, monkeypatch):
    from yaa_lite.remote.files import RemoteFiles

    root = tmp_path / "shared"
    root.mkdir()
    (root / "source.txt").write_text("published output", encoding="utf-8")
    (root / "out").mkdir()
    files = RemoteFiles(root)
    original_copy = files.copy_file
    stopped = [False]

    def copy_then_stop(source, destination, new_name="", *, cancelled=None):
        result = original_copy(source, destination, new_name, cancelled=lambda: False)
        stopped[0] = True
        return result

    monkeypatch.setattr(files, "copy_file", copy_then_stop)
    nodes = parse_workflow_graph({"nodes": [
        {"key": "copy", "kind": "file_write", "tool": "copy_file",
         "arguments": {"source": "source.txt", "destination_folder": "out"}},
    ]})
    checkpoints, recorded = [], []

    state, _ = execute_mixed_workflow_graph(
        nodes, files, lambda *_: "", lambda *_: None,
        lambda ordinal, tool, status: checkpoints.append((ordinal, tool, status)) or True,
        permitted=lambda: True, cancelled=lambda: stopped[0],
        record_result=lambda *args: recorded.append(args) or True,
    )

    assert state == "unverified"
    assert (root / "source.txt").is_file()
    assert (root / "out" / "source.txt").is_file()
    assert checkpoints == [(1, "copy_file", "pending"), (1, "copy_file", "unknown")]
    assert recorded == []
