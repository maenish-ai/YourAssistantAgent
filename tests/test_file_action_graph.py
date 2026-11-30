import pytest

from yaa_lite.remote.file_action_graph import (
    FileActionNode,
    encode_graph,
    execute_graph,
    is_file_action_candidate,
    parse_model_graph,
    preview_graph,
    validate_file_plan,
)
from yaa_lite.remote.files import PartialFileMove, RemoteFiles


def _files(tmp_path):
    root = tmp_path / "shared"
    root.mkdir()
    return RemoteFiles(root)


def _copy_into_created_folder():
    return parse_model_graph({
        "nodes": [
            {"key": "copy", "tool": "copy_file", "source": "report.txt",
             "destination_from": "archive", "depends_on": ["archive"]},
            {"key": "archive", "tool": "create_folder", "parent": "", "name": "archive"},
        ]
    })


def test_model_graph_orders_typed_folder_output_and_persists_no_paths(tmp_path):
    files = _files(tmp_path)
    (files.root / "report.txt").write_text("safe report", encoding="utf-8")
    nodes = _copy_into_created_folder()

    assert [node.key for node in nodes] == ["archive", "copy"]
    plan = validate_file_plan(nodes, files)
    assert plan["targets"] == {"archive": "archive", "copy": "archive/report.txt"}
    preview = preview_graph(nodes, files)
    assert "إنشاء مجلد: archive" in preview
    assert "report.txt إلى archive/report.txt" in preview

    ledger = encode_graph(nodes)
    assert "report.txt" not in ledger
    assert '"name":"archive"' not in ledger
    assert '"tool":"create_folder"' in ledger


def test_execute_graph_creates_folder_then_copies_only_after_dispatch(tmp_path):
    files = _files(tmp_path)
    (files.root / "report.txt").write_text("safe report", encoding="utf-8")
    nodes = _copy_into_created_folder()
    calls, checkpoints, published = [], [], []

    def publish(ordinal, node):
        published.append((ordinal, node.key))

    def checkpoint(ordinal, tool, state):
        checkpoints.append((ordinal, tool, state))

    state, result = execute_graph(
        nodes, files,
        lambda ordinal, node: calls.append((ordinal, node.tool)),
        checkpoint,
        permitted=lambda: True,
        cancelled=lambda: False,
    )
    assert state == "done"
    assert (files.root / "archive" / "report.txt").read_text(encoding="utf-8") == "safe report"
    assert calls == [(1, "create_folder"), (2, "copy_file")]
    assert checkpoints == [
        (1, "create_folder", "pending"), (1, "create_folder", "returned"),
        (2, "copy_file", "pending"), (2, "copy_file", "returned"),
    ]
    assert "archive/report.txt" in result


@pytest.mark.parametrize("arguments", [
    None,
    {},
    {"nodes": []},
    {"nodes": [{"key": "a", "tool": "shell"}]},
    {"nodes": [{"key": "a", "tool": "copy_file", "source": "a", "destination_folder": "", "command": "del"}]},
    {"nodes": [{"key": "a", "tool": "copy_file", "source": "a", "destination_from": "b"}]},
    {"nodes": [{"key": "a", "tool": "copy_file", "source": "a", "destination_from": "b", "depends_on": ["b"]},
               {"key": "b", "tool": "copy_file", "source": "b", "destination_folder": ""}]},
    {"nodes": [{"key": "a", "tool": "create_folder", "parent_from": "b", "name": "one", "depends_on": ["b"]},
               {"key": "b", "tool": "create_folder", "parent_from": "a", "name": "two", "depends_on": ["a"]}]},
    {"nodes": [{"key": "a", "tool": "create_folder", "parent": "", "name": "one"},
               {"key": "a", "tool": "create_folder", "parent": "", "name": "two"}]},
])
def test_model_graph_rejects_unknown_tools_extra_fields_bad_refs_and_cycles(arguments):
    with pytest.raises(ValueError):
        parse_model_graph(arguments)


def test_file_plan_rejects_paths_outside_shared_area_and_existing_targets(tmp_path):
    files = _files(tmp_path)
    (files.root / "report.txt").write_text("safe report", encoding="utf-8")
    outside = parse_model_graph({"nodes": [
        {"key": "copy", "tool": "copy_file", "source": "../report.txt", "destination_folder": ""}
    ]})
    with pytest.raises(ValueError):
        validate_file_plan(outside, files)

    (files.root / "archive").mkdir()
    existing = parse_model_graph({"nodes": [
        {"key": "folder", "tool": "create_folder", "parent": "", "name": "archive"}
    ]})
    with pytest.raises(ValueError):
        validate_file_plan(existing, files)


def test_file_plan_rejects_duplicate_targets_and_reused_sources(tmp_path):
    files = _files(tmp_path)
    (files.root / "report.txt").write_text("safe report", encoding="utf-8")
    duplicate_folders = parse_model_graph({"nodes": [
        {"key": "first", "tool": "create_folder", "parent": "", "name": "archive"},
        {"key": "second", "tool": "create_folder", "parent": "", "name": "ARCHIVE"},
    ]})
    with pytest.raises(ValueError):
        validate_file_plan(duplicate_folders, files)

    (files.root / "one").mkdir()
    (files.root / "two").mkdir()
    repeated_source = parse_model_graph({"nodes": [
        {"key": "one", "tool": "copy_file", "source": "report.txt", "destination_folder": "one"},
        {"key": "two", "tool": "copy_file", "source": "report.txt", "destination_folder": "two"},
    ]})
    with pytest.raises(ValueError):
        validate_file_plan(repeated_source, files)


def test_uncertain_move_stops_graph_and_leaves_later_actions_unstarted(tmp_path):
    class UncertainFiles(RemoteFiles):
        def move_file(self, source, destination_folder, new_name=""):
            raise PartialFileMove("destination may already be published")

    files = UncertainFiles(_files(tmp_path).root)
    (files.root / "report.txt").write_text("safe report", encoding="utf-8")
    (files.root / "destination").mkdir()
    nodes = parse_model_graph({"nodes": [
        {"key": "move", "tool": "move_file", "source": "report.txt", "destination_folder": "destination"},
        {"key": "later", "tool": "create_folder", "parent": "", "name": "later"},
    ]})
    checkpoints = []

    state, result = execute_graph(
        nodes, files, lambda *_: None, lambda *args: checkpoints.append(args),
        permitted=lambda: True, cancelled=lambda: False,
    )
    assert state == "unverified"
    assert "غير مؤكدة" in result
    assert checkpoints == [(1, "move_file", "pending"), (1, "move_file", "unknown")]
    assert not (files.root / "later").exists()


def test_permission_revocation_after_first_write_prevents_dependent_write(tmp_path):
    files = _files(tmp_path)
    (files.root / "report.txt").write_text("safe report", encoding="utf-8")
    nodes = _copy_into_created_folder()
    permission = iter([True, True, False])
    checkpoints = []

    state, _ = execute_graph(
        nodes, files, lambda *_: None, lambda *args: checkpoints.append(args),
        permitted=lambda: next(permission), cancelled=lambda: False,
    )
    assert state == "stopped"
    assert (files.root / "archive").is_dir()
    assert not (files.root / "archive" / "report.txt").exists()
    assert checkpoints == [(1, "create_folder", "pending"), (1, "create_folder", "returned")]


@pytest.mark.parametrize("text", [
    "انسخ الملف report.txt إلى مجلد archive",
    "create a folder named archive",
    "move file report.txt to folder archive",
    "extract zip archive into folder output",
])
def test_file_action_candidate_accepts_supported_explicit_requests(text):
    assert is_file_action_candidate(text)


@pytest.mark.parametrize("text", [
    "شو يعني copy file",
    "how to copy a file",
    "don't copy the file",
    "copy file and upload to GitHub",
    "move folder to desktop",
    "اعرض الملفات بس",
])
def test_file_action_candidate_rejects_discussion_negation_or_unsupported_work(text):
    assert not is_file_action_candidate(text)
