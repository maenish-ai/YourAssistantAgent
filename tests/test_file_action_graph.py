import pytest

from yaa_lite.remote.file_action_graph import (
    encode_graph,
    execute_graph,
    is_file_action_candidate,
    parse_model_graph,
    preview_graph,
    requested_tools,
    validate_file_plan,
    validate_graph_for_request,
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
        return True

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
        nodes, files, lambda *_: None, lambda *args: checkpoints.append(args) or True,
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
        nodes, files, lambda *_: None, lambda *args: checkpoints.append(args) or True,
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

def test_requested_operations_are_exact_and_new_folder_is_typed():
    assert requested_tools("copy file report.txt to new folder archive") == ("create_folder", "copy_file")
    assert requested_tools("create a folder and extract zip archive into it") == ("create_folder", "extract_zip")
    assert requested_tools("copy file and upload to GitHub") == ()
    assert requested_tools("don't move the file") == ()


def test_graph_cannot_add_or_omit_requested_mutation_types():
    move = parse_model_graph({"nodes": [
        {"key": "move", "tool": "move_file", "source": "report.txt", "destination_folder": "archive"}
    ]})
    with pytest.raises(ValueError):
        validate_graph_for_request("copy file report.txt to folder archive", move)

    copy_only = parse_model_graph({"nodes": [
        {"key": "copy", "tool": "copy_file", "source": "report.txt", "destination_folder": "archive"}
    ]})
    with pytest.raises(ValueError):
        validate_graph_for_request("create folder archive and copy file report.txt into it", copy_only)


def test_checkpoint_failure_prevents_first_file_mutation(tmp_path):
    files = _files(tmp_path)
    nodes = parse_model_graph({"nodes": [
        {"key": "folder", "tool": "create_folder", "parent": "", "name": "archive"}
    ]})
    state, result = execute_graph(
        nodes, files, lambda *_: None, lambda *_: False,
        permitted=lambda: True, cancelled=lambda: False,
    )
    assert state == "failed"
    assert "لم أرسل أي تغيير" in result
    assert not (files.root / "archive").exists()


def test_return_checkpoint_failure_stops_dependents_and_leaves_result_unverified(tmp_path):
    files = _files(tmp_path)
    (files.root / "report.txt").write_text("safe report", encoding="utf-8")
    nodes = _copy_into_created_folder()
    states = []

    def checkpoint(ordinal, tool, state):
        states.append((ordinal, tool, state))
        return state == "pending"

    result_state, _ = execute_graph(
        nodes, files, lambda *_: None, checkpoint,
        permitted=lambda: True, cancelled=lambda: False,
    )
    assert result_state == "unverified"
    assert (files.root / "archive").is_dir()
    assert not (files.root / "archive" / "report.txt").exists()
    assert states == [(1, "create_folder", "pending"), (1, "create_folder", "returned")]


def test_file_action_run_ledger_is_private_and_blocks_unresolved_writes(tmp_path):
    from yaa_lite.storage.db import ChatDB

    db = ChatDB(tmp_path / "chat.sqlite")
    session_id = db.create_session("hammer")
    nodes = _copy_into_created_folder()
    run_id = db.start_file_action_graph_run(session_id, nodes)
    assert run_id is not None
    run = db.get_desktop_run(session_id, run_id)
    assert run["kind"] == "file_action_graph"
    assert "report.txt" not in run["graph_json"]
    assert '"tool":"copy_file"' in run["graph_json"]
    assert db.checkpoint_desktop_step(run_id, 1, "create_folder", "pending") is True
    unresolved = db.unresolved_desktop_mutation(session_id)
    assert unresolved["tool"] == "create_folder"
    assert db.start_file_action_graph_run(session_id, nodes) is None
    assert db.resolve_desktop_step(session_id, run_id, 1, "not_done") is True
    assert db.unresolved_desktop_mutation(session_id) is None
    db.finish_desktop_run(run_id, "stopped")


def test_execute_graph_moves_file_to_existing_destination_without_overwrite(tmp_path):
    files = _files(tmp_path)
    (files.root / "report.txt").write_text("move me", encoding="utf-8")
    (files.root / "archive").mkdir()
    nodes = parse_model_graph({"nodes": [
        {"key": "move", "tool": "move_file", "source": "report.txt", "destination_folder": "archive"}
    ]})
    state, result = execute_graph(
        nodes, files, lambda *_: None, lambda *args: True,
        permitted=lambda: True, cancelled=lambda: False,
    )
    assert state == "done"
    assert not (files.root / "report.txt").exists()
    assert (files.root / "archive" / "report.txt").read_text(encoding="utf-8") == "move me"
    assert "archive/report.txt" in result


def test_execute_graph_extracts_zip_into_a_new_folder(tmp_path):
    import zipfile

    files = _files(tmp_path)
    archive = files.root / "bundle.zip"
    with zipfile.ZipFile(archive, "w") as zipped:
        zipped.writestr("inside.txt", "zip content")
    nodes = parse_model_graph({"nodes": [
        {"key": "extract", "tool": "extract_zip", "path": "bundle.zip",
         "destination_folder": "", "new_name": "unpacked"}
    ]})
    state, result = execute_graph(
        nodes, files, lambda *_: None, lambda *args: True,
        permitted=lambda: True, cancelled=lambda: False,
    )
    assert state == "done"
    assert (files.root / "unpacked" / "inside.txt").read_text(encoding="utf-8") == "zip content"
    assert "unpacked" in result

