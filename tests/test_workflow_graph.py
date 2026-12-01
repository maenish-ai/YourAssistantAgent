import json

import pytest

from yaa_lite.agent.workflow_graph import (
    WorkflowNode, decode_workflow_resume_payload, encode_workflow_graph,
    encode_workflow_resume_payload, parse_workflow_graph, planner_tool_schema,
    remaining_workflow_graph, validate_workflow_graph,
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
    assert item["properties"]["kind"]["enum"] == ["read", "file_write"]
    assert "shell" not in item["properties"]["tool"]["enum"]
    assert "delete" not in item["properties"]["tool"]["enum"]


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

    assert [node.key for node in remaining] == ["copy"]
    assert remaining[0].arguments["destination_folder"] == "archive"
    assert "destination_from" not in remaining[0].arguments
    assert remaining[0].dependencies == ()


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


def test_remaining_read_only_workflow_can_be_fully_complete():
    nodes = parse_workflow_graph({"nodes": [
        {"key": "inventory", "kind": "read", "tool": "windows", "arguments": {}},
    ]})
    steps = [{"step": 1, "tool": "list_windows", "state": "returned"}]
    assert remaining_workflow_graph(nodes, steps) == ()

