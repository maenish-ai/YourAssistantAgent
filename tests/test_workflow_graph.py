import pytest

from yaa_lite.agent.workflow_graph import (
    WorkflowNode, parse_workflow_graph, planner_tool_schema, validate_workflow_graph,
)


def test_mixed_graph_orders_read_gate_and_typed_file_outputs():
    nodes = parse_workflow_graph({"nodes": [
        {"key": "copy", "kind": "file_write", "tool": "copy_file",
         "arguments": {"source": "report.txt", "destination_from": "folder"},
         "depends_on": ["inventory", "folder"]},
        {"key": "inventory", "kind": "read", "tool": "windows", "arguments": {}},
        {"key": "folder", "kind": "file_write", "tool": "create_folder",
         "arguments": {"parent": "", "name": "archive"}},
    ]})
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
