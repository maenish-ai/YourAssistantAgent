import sqlite3

import pytest

from yaa_lite.remote.file_action_graph import (
    capture_output_evidence,
    encode_graph,
    execute_graph,
    is_file_action_candidate,
    parse_model_graph,
    preview_graph,
    remaining_file_action_graph,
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
        def move_file(self, source, destination_folder, new_name="", *, cancelled=None):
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


def test_unexpected_post_write_path_is_unknown_not_rejected(tmp_path):
    class MisreportingFiles(RemoteFiles):
        def create_folder(self, parent, name):
            result = super().create_folder(parent, name)
            return {**result, "path": "unexpected/location"}

    files = MisreportingFiles(_files(tmp_path).root)
    nodes = parse_model_graph({"nodes": [
        {"key": "folder", "tool": "create_folder", "parent": "", "name": "archive"},
        {"key": "later", "tool": "create_folder", "parent": "", "name": "later"},
    ]})
    checkpoints = []

    state, result = execute_graph(
        nodes, files, lambda *_: None, lambda *args: checkpoints.append(args) or True,
        permitted=lambda: True, cancelled=lambda: False,
    )

    assert state == "unverified"
    assert "غير مؤكدة" in result
    assert (files.root / "archive").is_dir()
    assert not (files.root / "later").exists()
    assert checkpoints == [
        (1, "create_folder", "pending"),
        (1, "create_folder", "unknown"),
    ]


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



def test_resume_skips_completed_folder_and_rewrites_its_typed_reference(tmp_path):
    files = _files(tmp_path)
    (files.root / "report.txt").write_text("safe report", encoding="utf-8")
    nodes = _copy_into_created_folder()
    (files.root / "archive").mkdir()
    evidence = {"archive": capture_output_evidence(files, nodes[0], "archive")}
    steps = [
        {"step": 1, "tool": "create_folder", "state": "returned"},
        {"step": 2, "tool": "copy_file", "state": "planned"},
    ]

    remaining = remaining_file_action_graph(nodes, steps, files, evidence)

    assert len(remaining) == 1
    assert remaining[0].tool == "copy_file"
    assert remaining[0].arguments["destination_folder"] == "archive"
    assert "destination_from" not in remaining[0].arguments
    assert remaining[0].dependencies == ()

    state, _ = execute_graph(
        remaining, files, lambda *_: None, lambda *_: True,
        permitted=lambda: True, cancelled=lambda: False,
    )
    assert state == "done"
    assert (files.root / "archive" / "report.txt").read_text(encoding="utf-8") == "safe report"


def test_resume_rejects_a_completed_file_whose_content_changed(tmp_path):
    files = _files(tmp_path)
    (files.root / "report.txt").write_text("original", encoding="utf-8")
    (files.root / "out").mkdir()
    nodes = parse_model_graph({"nodes": [
        {"key": "copy", "tool": "copy_file", "source": "report.txt", "destination_folder": "out"}
    ]})
    state, _ = execute_graph(
        nodes, files, lambda *_: None, lambda *_: True,
        permitted=lambda: True, cancelled=lambda: False,
    )
    assert state == "done"
    evidence = {"copy": capture_output_evidence(files, nodes[0], "out/report.txt")}
    (files.root / "out" / "report.txt").write_text("changed after completion", encoding="utf-8")
    steps = [{"step": 1, "tool": "copy_file", "state": "returned"}]

    with pytest.raises(ValueError, match="changed"):
        remaining_file_action_graph(nodes, steps, files, evidence)


def test_resume_refuses_unresolved_pending_or_unknown_writes():
    nodes = parse_model_graph({"nodes": [
        {"key": "folder", "tool": "create_folder", "parent": "", "name": "archive"}
    ]})
    for state in ("pending", "unknown"):
        steps = [{"step": 1, "tool": "create_folder", "state": state}]
        with pytest.raises(ValueError, match="reconciled"):
            remaining_file_action_graph(nodes, steps)


def test_encrypted_file_action_resume_survives_reopen_and_rejects_changed_plan(tmp_path):
    from yaa_lite.security.manager import SecurityManager
    from yaa_lite.storage.db import ChatDB

    files = _files(tmp_path)
    (files.root / "report.txt").write_text("safe report", encoding="utf-8")
    security = SecurityManager(tmp_path / "security")
    security.setup("synthetic test passphrase")
    db_path = tmp_path / "secure.sqlite3"
    db = ChatDB(db_path, memory_security=security)
    session_id = db.create_session("hammer")
    nodes = _copy_into_created_folder()
    run_id = db.start_file_action_graph_run(session_id, nodes)
    assert run_id is not None

    from contextlib import closing
    from yaa_lite.storage.encrypted_sqlite import open_database_snapshot
    with closing(open_database_snapshot(db_path, security.master_key())) as connection:
        payload = connection.execute(
            "SELECT payload FROM desktop_run_payloads WHERE run_id=?", (run_id,)
        ).fetchone()[0]
        graph_json = connection.execute(
            "SELECT graph_json FROM desktop_runs WHERE id=?", (run_id,)
        ).fetchone()[0]
    assert b"report.txt" not in payload
    assert b"archive" not in payload
    assert "report.txt" not in graph_json

    assert db.checkpoint_desktop_step(run_id, 1, "create_folder", "pending")
    (files.root / "archive").mkdir()
    evidence = capture_output_evidence(files, nodes[0], "archive")
    assert db.checkpoint_file_action_step(run_id, 1, "create_folder", evidence)
    db.finish_desktop_run(run_id, "stopped")

    reopened = ChatDB(db_path, memory_security=security)
    saved = reopened.get_file_action_graph_resume(session_id, run_id)
    assert saved is not None
    remaining = remaining_file_action_graph(saved["nodes"], saved["steps"], files, saved["evidence"])
    assert len(remaining) == 1 and remaining[0].tool == "copy_file"

    altered = parse_model_graph({"nodes": [
        {"key": "copy", "tool": "copy_file", "source": "other.txt",
         "destination_folder": "archive"}
    ]})
    assert reopened.start_file_action_graph_run(
        session_id, altered, source_run_id=run_id
    ) is None

    child = reopened.start_file_action_graph_run(
        session_id, remaining, source_run_id=run_id
    )
    assert child is not None
    assert reopened.get_desktop_run(session_id, child)["source_run_id"] == run_id
    assert reopened.start_file_action_graph_run(
        session_id, remaining, source_run_id=run_id
    ) is None


def test_disabling_session_memory_deletes_encrypted_file_action_resume_payload(tmp_path):
    from yaa_lite.security.manager import SecurityManager
    from yaa_lite.storage.db import ChatDB

    security = SecurityManager(tmp_path / "security")
    security.setup("synthetic test passphrase")
    db = ChatDB(tmp_path / "secure.sqlite3", memory_security=security)
    session_id = db.create_session("hammer")
    nodes = parse_model_graph({"nodes": [
        {"key": "folder", "tool": "create_folder", "parent": "", "name": "archive"}
    ]})
    run_id = db.start_file_action_graph_run(session_id, nodes)
    assert db.get_file_action_graph_resume(session_id, run_id) is not None

    db.update_session(session_id, memory_enabled=False)

    assert db.get_file_action_graph_resume(session_id, run_id) is None
    from contextlib import closing
    from yaa_lite.storage.encrypted_sqlite import open_database_snapshot
    with closing(open_database_snapshot(db.path, security.master_key())) as connection:
        assert connection.execute(
            "SELECT 1 FROM desktop_run_payloads WHERE run_id=?", (run_id,)
        ).fetchone() is None


def test_resume_rejects_a_completed_move_when_the_source_has_returned(tmp_path):
    files = _files(tmp_path)
    (files.root / "report.txt").write_text("move me", encoding="utf-8")
    (files.root / "archive").mkdir()
    nodes = parse_model_graph({"nodes": [
        {"key": "move", "tool": "move_file", "source": "report.txt", "destination_folder": "archive"}
    ]})
    state, _ = execute_graph(
        nodes, files, lambda *_: None, lambda *_: True,
        permitted=lambda: True, cancelled=lambda: False,
    )
    assert state == "done"
    evidence = {"move": capture_output_evidence(files, nodes[0], "archive/report.txt")}
    (files.root / "report.txt").write_text("unexpected replacement", encoding="utf-8")
    steps = [{"step": 1, "tool": "move_file", "state": "returned"}]

    with pytest.raises(ValueError, match="original source"):
        remaining_file_action_graph(nodes, steps, files, evidence)


def test_execute_graph_records_bounded_output_evidence(tmp_path):
    files = _files(tmp_path)
    (files.root / "report.txt").write_text("evidence sample", encoding="utf-8")
    (files.root / "out").mkdir()
    nodes = parse_model_graph({"nodes": [
        {"key": "copy", "tool": "copy_file", "source": "report.txt", "destination_folder": "out"}
    ]})
    checkpoints, recorded = [], []

    state, _ = execute_graph(
        nodes, files, lambda *_: None,
        lambda *args: checkpoints.append(args) or True,
        permitted=lambda: True, cancelled=lambda: False,
        record_result=lambda ordinal, tool, evidence: recorded.append((ordinal, tool, evidence)) or True,
    )

    assert state == "done"
    assert checkpoints == [(1, "copy_file", "pending")]
    assert recorded[0][0:2] == (1, "copy_file")
    assert recorded[0][2]["kind"] == "file"
    assert recorded[0][2]["size"] == len("evidence sample")


def test_copy_output_can_feed_a_second_copy_without_reinventing_a_path(tmp_path):
    files = _files(tmp_path)
    (files.root / "report.txt").write_text("typed dataflow", encoding="utf-8")
    (files.root / "stage").mkdir()
    (files.root / "final").mkdir()
    nodes = parse_model_graph({"nodes": [
        {"key": "staged", "tool": "copy_file", "source": "report.txt",
         "destination_folder": "stage"},
        {"key": "final_copy", "tool": "copy_file", "source_from": "staged",
         "destination_folder": "final", "depends_on": ["staged"]},
    ]})

    plan = validate_file_plan(nodes, files)
    assert plan["targets"] == {
        "staged": "stage/report.txt",
        "final_copy": "final/report.txt",
    }
    state, _ = execute_graph(
        nodes, files, lambda *_: None, lambda *_: True,
        permitted=lambda: True, cancelled=lambda: False,
    )

    assert state == "done"
    assert (files.root / "final" / "report.txt").read_text(encoding="utf-8") == "typed dataflow"


def test_copy_output_can_feed_zip_extraction_as_a_typed_file_input(tmp_path):
    import zipfile

    files = _files(tmp_path)
    (files.root / "stage").mkdir()
    archive = files.root / "bundle.zip"
    with zipfile.ZipFile(archive, "w") as zipped:
        zipped.writestr("docs/readme.txt", "unpacked from a referenced output")
    nodes = parse_model_graph({"nodes": [
        {"key": "staged_zip", "tool": "copy_file", "source": "bundle.zip",
         "destination_folder": "stage"},
        {"key": "unpack", "tool": "extract_zip", "path_from": "staged_zip",
         "destination_folder": "", "new_name": "unpacked", "depends_on": ["staged_zip"]},
    ]})

    state, _ = execute_graph(
        nodes, files, lambda *_: None, lambda *_: True,
        permitted=lambda: True, cancelled=lambda: False,
    )

    assert state == "done"
    assert (files.root / "unpacked" / "docs" / "readme.txt").read_text(
        encoding="utf-8"
    ) == "unpacked from a referenced output"


def test_typed_file_references_reject_directory_and_zip_outputs():
    with pytest.raises(ValueError, match="File references"):
        parse_model_graph({"nodes": [
            {"key": "folder", "tool": "create_folder", "parent": "", "name": "archive"},
            {"key": "copy", "tool": "copy_file", "source_from": "folder",
             "destination_folder": "", "depends_on": ["folder"]},
        ]})
    with pytest.raises(ValueError, match="File references"):
        parse_model_graph({"nodes": [
            {"key": "unpack", "tool": "extract_zip", "path": "bundle.zip",
             "destination_folder": "", "new_name": "unpacked"},
            {"key": "copy", "tool": "copy_file", "source_from": "unpack",
             "destination_folder": "", "depends_on": ["unpack"]},
        ]})


def test_resume_rewrites_completed_file_output_reference_to_literal_source(tmp_path):
    files = _files(tmp_path)
    (files.root / "report.txt").write_text("resume from output", encoding="utf-8")
    (files.root / "stage").mkdir()
    (files.root / "final").mkdir()
    nodes = parse_model_graph({"nodes": [
        {"key": "staged", "tool": "copy_file", "source": "report.txt",
         "destination_folder": "stage"},
        {"key": "final_copy", "tool": "copy_file", "source_from": "staged",
         "destination_folder": "final", "depends_on": ["staged"]},
    ]})
    files.copy_file("report.txt", "stage")
    evidence = {"staged": capture_output_evidence(files, nodes[0], "stage/report.txt")}
    steps = [
        {"step": 1, "tool": "copy_file", "state": "returned"},
        {"step": 2, "tool": "copy_file", "state": "planned"},
    ]

    remaining = remaining_file_action_graph(nodes, steps, files, evidence)

    assert len(remaining) == 1
    assert remaining[0].arguments["source"] == "stage/report.txt"
    assert "source_from" not in remaining[0].arguments
    assert remaining[0].dependencies == ()
    state, _ = execute_graph(
        remaining, files, lambda *_: None, lambda *_: True,
        permitted=lambda: True, cancelled=lambda: False,
    )
    assert state == "done"
    assert (files.root / "final" / "report.txt").read_text(encoding="utf-8") == "resume from output"


def test_resume_verifies_completed_move_that_consumed_an_earlier_file_output(tmp_path):
    files = _files(tmp_path)
    (files.root / "report.txt").write_text("move chained output", encoding="utf-8")
    for folder in ("stage", "archive", "final"):
        (files.root / folder).mkdir()
    nodes = parse_model_graph({"nodes": [
        {"key": "staged", "tool": "copy_file", "source": "report.txt",
         "destination_folder": "stage"},
        {"key": "moved", "tool": "move_file", "source_from": "staged",
         "destination_folder": "archive", "depends_on": ["staged"]},
        {"key": "final_copy", "tool": "copy_file", "source_from": "moved",
         "destination_folder": "final", "depends_on": ["moved"]},
    ]})
    files.copy_file("report.txt", "stage")
    staged_evidence = capture_output_evidence(files, nodes[0], "stage/report.txt")
    files.move_file("stage/report.txt", "archive")
    moved_evidence = capture_output_evidence(files, nodes[1], "archive/report.txt")
    steps = [
        {"step": 1, "tool": "copy_file", "state": "returned"},
        {"step": 2, "tool": "move_file", "state": "returned"},
        {"step": 3, "tool": "copy_file", "state": "planned"},
    ]

    remaining = remaining_file_action_graph(
        nodes, steps, files, {"staged": staged_evidence, "moved": moved_evidence}
    )

    assert len(remaining) == 1
    assert remaining[0].arguments["source"] == "archive/report.txt"
    assert "source_from" not in remaining[0].arguments
    state, _ = execute_graph(
        remaining, files, lambda *_: None, lambda *_: True,
        permitted=lambda: True, cancelled=lambda: False,
    )
    assert state == "done"
    assert (files.root / "final" / "report.txt").read_text(encoding="utf-8") == "move chained output"


def test_copying_a_zip_archive_is_recognized_as_a_file_action():
    assert requested_tools("copy the ZIP archive to staging and extract it") == (
        "copy_file", "extract_zip"
    )


def test_extract_zip_directory_output_can_feed_typed_folder_and_destination_inputs(tmp_path):
    import zipfile

    files = _files(tmp_path)
    (files.root / "report.txt").write_text("owner-approved report", encoding="utf-8")
    with zipfile.ZipFile(files.root / "bundle.zip", "w") as archive:
        archive.writestr("existing.txt", "from archive")

    nodes = parse_model_graph({"nodes": [
        {"key": "copy", "tool": "copy_file", "source": "report.txt",
         "destination_from": "unpack", "depends_on": ["unpack"]},
        {"key": "nested", "tool": "create_folder", "parent_from": "unpack",
         "name": "nested", "depends_on": ["unpack"]},
        {"key": "unpack", "tool": "extract_zip", "path": "bundle.zip",
         "destination_folder": "", "new_name": "unpacked"},
    ]})

    plan = validate_file_plan(nodes, files)
    assert plan["sources"] == {"unpack": "bundle.zip", "copy": "report.txt"}
    assert plan["folder_outputs"]["unpack"] == "unpacked"
    preview = preview_graph(nodes, files)
    assert "فك ZIP bundle.zip داخل unpacked" in preview
    assert "نسخ report.txt إلى unpacked/report.txt" in preview

    state, _ = execute_graph(
        nodes, files, lambda *_: None, lambda *_: True,
        permitted=lambda: True, cancelled=lambda: False,
    )
    assert state == "done"
    assert (files.root / "unpacked" / "existing.txt").read_text(encoding="utf-8") == "from archive"
    assert (files.root / "unpacked" / "report.txt").read_text(encoding="utf-8") == "owner-approved report"
    assert (files.root / "unpacked" / "nested").is_dir()


def test_file_output_cannot_be_used_as_a_typed_directory(tmp_path):
    files = _files(tmp_path)
    (files.root / "report.txt").write_text("report", encoding="utf-8")
    with pytest.raises(ValueError, match="Directory references"):
        parse_model_graph({"nodes": [
            {"key": "copy", "tool": "copy_file", "source": "report.txt", "destination_folder": ""},
            {"key": "folder", "tool": "create_folder", "parent_from": "copy",
             "name": "nested", "depends_on": ["copy"]},
        ]})


def test_completed_extract_zip_output_is_verified_and_rewritten_for_resume(tmp_path):
    import zipfile

    files = _files(tmp_path)
    with zipfile.ZipFile(files.root / "bundle.zip", "w") as archive:
        archive.writestr("inside.txt", "stable")
    nodes = parse_model_graph({"nodes": [
        {"key": "unpack", "tool": "extract_zip", "path": "bundle.zip",
         "destination_folder": "", "new_name": "unpacked"},
        {"key": "copy", "tool": "copy_file", "source": "outside.txt",
         "destination_from": "unpack", "depends_on": ["unpack"]},
    ]})
    (files.root / "outside.txt").write_text("copy target", encoding="utf-8")
    files.extract_zip("bundle.zip", "", "unpacked")
    evidence = capture_output_evidence(files, nodes[0], "unpacked")
    steps = [
        {"step": 1, "tool": "extract_zip", "state": "returned"},
        {"step": 2, "tool": "copy_file", "state": "planned"},
    ]

    remaining = remaining_file_action_graph(
        nodes, steps, files=files, evidence={"unpack": evidence}
    )
    assert len(remaining) == 1
    assert remaining[0].key == "copy"
    assert remaining[0].arguments["destination_folder"] == "unpacked"
    assert "destination_from" not in remaining[0].arguments
    assert remaining[0].dependencies == ()

    (files.root / "unpacked" / "inside.txt").write_text("changed", encoding="utf-8")
    with pytest.raises(ValueError, match="extracted directory changed"):
        remaining_file_action_graph(
            nodes, steps, files=files, evidence={"unpack": evidence}
        )


def test_copied_file_output_can_feed_a_later_copy_source(tmp_path):
    files = _files(tmp_path)
    (files.root / "source.txt").write_text("typed chain", encoding="utf-8")
    (files.root / "stage").mkdir()
    (files.root / "final").mkdir()
    nodes = parse_model_graph({"nodes": [
        {"key": "first", "tool": "copy_file", "source": "source.txt",
         "destination_folder": "stage"},
        {"key": "second", "tool": "copy_file", "source_from": "first",
         "destination_folder": "final", "depends_on": ["first"]},
    ]})

    plan = validate_file_plan(nodes, files)
    assert plan["sources"] == {"first": "source.txt", "second": "stage/source.txt"}
    assert plan["targets"] == {"first": "stage/source.txt", "second": "final/source.txt"}
    checkpoints = []
    state, _ = execute_graph(
        nodes, files, lambda *_: None, lambda *args: checkpoints.append(args) or True,
        permitted=lambda: True, cancelled=lambda: False,
    )
    assert state == "done"
    assert (files.root / "final" / "source.txt").read_text(encoding="utf-8") == "typed chain"
    assert checkpoints == [
        (1, "copy_file", "pending"), (1, "copy_file", "returned"),
        (2, "copy_file", "pending"), (2, "copy_file", "returned"),
    ]


def test_copied_zip_output_can_feed_later_extraction_path(tmp_path):
    import zipfile

    files = _files(tmp_path)
    (files.root / "stage").mkdir()
    with zipfile.ZipFile(files.root / "bundle.zip", "w") as archive:
        archive.writestr("inside.txt", "typed archive chain")
    nodes = parse_model_graph({"nodes": [
        {"key": "copy", "tool": "copy_file", "source": "bundle.zip",
         "destination_folder": "stage"},
        {"key": "extract", "tool": "extract_zip", "path_from": "copy",
         "destination_folder": "", "new_name": "unpacked", "depends_on": ["copy"]},
    ]})

    plan = validate_file_plan(nodes, files)
    assert plan["sources"] == {"copy": "bundle.zip", "extract": "stage/bundle.zip"}
    assert plan["targets"] == {"copy": "stage/bundle.zip", "extract": "unpacked"}
    state, _ = execute_graph(
        nodes, files, lambda *_: None, lambda *_: True,
        permitted=lambda: True, cancelled=lambda: False,
    )
    assert state == "done"
    assert (files.root / "unpacked" / "inside.txt").read_text(encoding="utf-8") == "typed archive chain"


def test_typed_file_reference_rejects_directory_producer(tmp_path):
    with pytest.raises(ValueError, match="File references"):
        parse_model_graph({"nodes": [
            {"key": "folder", "tool": "create_folder", "parent": "", "name": "stage"},
            {"key": "copy", "tool": "copy_file", "source_from": "folder",
             "destination_folder": "", "depends_on": ["folder"]},
        ]})


def test_resume_resolves_verified_copy_output_as_remaining_file_source(tmp_path):
    files = _files(tmp_path)
    (files.root / "source.txt").write_text("resume typed chain", encoding="utf-8")
    (files.root / "stage").mkdir()
    (files.root / "final").mkdir()
    nodes = parse_model_graph({"nodes": [
        {"key": "first", "tool": "copy_file", "source": "source.txt",
         "destination_folder": "stage"},
        {"key": "second", "tool": "copy_file", "source_from": "first",
         "destination_folder": "final", "depends_on": ["first"]},
    ]})
    files.copy_file("source.txt", "stage")
    evidence = capture_output_evidence(files, nodes[0], "stage/source.txt")
    steps = [
        {"step": 1, "tool": "copy_file", "state": "returned"},
        {"step": 2, "tool": "copy_file", "state": "planned"},
    ]

    remaining = remaining_file_action_graph(
        nodes, steps, files=files, evidence={"first": evidence}
    )
    assert len(remaining) == 1
    assert remaining[0].key == "second"
    assert remaining[0].arguments["source"] == "stage/source.txt"
    assert "source_from" not in remaining[0].arguments
    assert remaining[0].dependencies == ()

    state, _ = execute_graph(
        remaining, files, lambda *_: None, lambda *_: True,
        permitted=lambda: True, cancelled=lambda: False,
    )
    assert state == "done"
    assert (files.root / "final" / "source.txt").read_text(encoding="utf-8") == "resume typed chain"


def _mixed_workflow_nodes():
    from yaa_lite.agent.workflow_graph import parse_workflow_graph

    return parse_workflow_graph({"nodes": [
        {"key": "copy", "kind": "file_write", "tool": "copy_file",
         "arguments": {"source": "report.txt", "destination_from": "folder"},
         "depends_on": ["inventory", "folder"]},
        {"key": "inventory", "kind": "read", "tool": "windows", "arguments": {}},
        {"key": "folder", "kind": "file_write", "tool": "create_folder",
         "arguments": {"parent": "", "name": "archive"}},
    ]})


def test_mixed_workflow_run_ledger_redacts_arguments_and_blocks_unresolved_writes(tmp_path):
    from yaa_lite.storage.db import ChatDB

    db = ChatDB(tmp_path / "mixed.sqlite3")
    session_id = db.create_session("hammer")
    nodes = _mixed_workflow_nodes()
    run_id = db.start_mixed_workflow_run(session_id, nodes)

    assert run_id is not None
    run = db.get_desktop_run(session_id, run_id)
    assert run["kind"] == "mixed_workflow"
    assert "report.txt" not in run["graph_json"]
    assert "archive" not in run["graph_json"]
    assert [step["tool"] for step in run["steps"]] == [
        "list_windows", "create_folder", "copy_file"
    ]
    assert db.checkpoint_desktop_step(run_id, 2, "create_folder", "pending")
    unresolved = db.unresolved_desktop_mutation(session_id)
    assert unresolved == {
        "run_id": run_id, "step": 2, "tool": "create_folder", "state": "pending"
    }
    assert db.start_file_action_graph_run(session_id, _copy_into_created_folder()) is None
    assert db.resolve_desktop_step(session_id, run_id, 2, "not_done")
    assert db.unresolved_desktop_mutation(session_id) is None
    db.finish_desktop_run(run_id, "stopped")


def test_mixed_workflow_resume_payload_is_encrypted_and_survives_reopen(tmp_path):
    from yaa_lite.security.manager import SecurityManager
    from yaa_lite.storage.db import ChatDB

    security = SecurityManager(tmp_path / "security")
    security.setup("synthetic test passphrase")
    db_path = tmp_path / "mixed-secure.sqlite3"
    db = ChatDB(db_path, memory_security=security)
    session_id = db.create_session("hammer")
    nodes = _mixed_workflow_nodes()
    run_id = db.start_mixed_workflow_run(session_id, nodes)
    assert run_id is not None

    from contextlib import closing
    from yaa_lite.storage.encrypted_sqlite import open_database_snapshot
    with closing(open_database_snapshot(db_path, security.master_key())) as connection:
        payload = connection.execute(
            "SELECT payload FROM desktop_run_payloads WHERE run_id=?", (run_id,)
        ).fetchone()[0]
        graph_json = connection.execute(
            "SELECT graph_json FROM desktop_runs WHERE id=?", (run_id,)
        ).fetchone()[0]
    assert b"report.txt" not in payload
    assert b"archive" not in payload
    assert "report.txt" not in graph_json
    assert "archive" not in graph_json

    assert db.checkpoint_desktop_step(run_id, 2, "create_folder", "pending")
    assert not db.checkpoint_mixed_workflow_step(
        run_id, 2, "create_folder", {"kind": "file", "size": 12, "sha256": "a" * 64}
    )
    evidence = {"kind": "directory", "device": 1, "inode": 2}
    assert db.checkpoint_mixed_workflow_step(run_id, 2, "create_folder", evidence)
    db.finish_desktop_run(run_id, "stopped")

    reopened = ChatDB(db_path, memory_security=security)
    saved = reopened.get_mixed_workflow_resume(session_id, run_id)
    assert saved is not None
    assert saved["nodes"] == nodes
    assert saved["evidence"] == {"folder": evidence}
    assert saved["steps"][1]["state"] == "returned"

    reopened.update_session(session_id, memory_enabled=False)
    assert reopened.get_mixed_workflow_resume(session_id, run_id) is None
    from contextlib import closing
    from yaa_lite.storage.encrypted_sqlite import open_database_snapshot
    with closing(open_database_snapshot(db_path, security.master_key())) as connection:
        assert connection.execute(
            "SELECT 1 FROM desktop_run_payloads WHERE run_id=?", (run_id,)
        ).fetchone() is None


def test_mixed_workflow_run_rejects_private_sessions(tmp_path):
    from yaa_lite.storage.db import ChatDB

    db = ChatDB(tmp_path / "mixed-private.sqlite3")
    session_id = db.create_session("hammer")
    db.update_session(session_id, is_private=True)
    assert db.start_mixed_workflow_run(session_id, _mixed_workflow_nodes()) is None




def test_move_cancellation_after_destination_publish_preserves_source(tmp_path, monkeypatch):
    files = _files(tmp_path)
    (files.root / "source.txt").write_text("keep the original", encoding="utf-8")
    (files.root / "out").mkdir()
    stopped = [False]
    original_import = files.import_file

    def publish_then_stop(*args, **kwargs):
        result = original_import(*args, **kwargs)
        stopped[0] = True
        return result

    monkeypatch.setattr(files, "import_file", publish_then_stop)
    with pytest.raises(PartialFileMove):
        files.move_file("source.txt", "out", cancelled=lambda: stopped[0])

    assert (files.root / "source.txt").read_text(encoding="utf-8") == "keep the original"
    assert (files.root / "out" / "source.txt").read_text(encoding="utf-8") == "keep the original"
    assert not list((files.root / "out").glob(".yaa-upload-*"))



def test_legacy_file_graph_stops_copy_before_atomic_publish(tmp_path):
    from yaa_lite.remote.files import RemoteFiles

    root = tmp_path / "shared"
    root.mkdir()
    (root / "source.txt").write_bytes(b"x" * 131072)
    (root / "out").mkdir()
    files = RemoteFiles(root)
    nodes = parse_model_graph({"nodes": [
        {"key": "copy", "tool": "copy_file", "source": "source.txt",
         "destination_folder": "out"},
    ]})
    calls, checkpoints = [0], []

    def cancelled():
        calls[0] += 1
        return calls[0] >= 4

    state, _ = execute_graph(
        nodes, files, lambda *_: None,
        lambda ordinal, tool, status: checkpoints.append((ordinal, tool, status)) or True,
        permitted=lambda: True, cancelled=cancelled,
    )

    assert state == "stopped"
    assert (root / "source.txt").is_file()
    assert not (root / "out" / "source.txt").exists()
    assert checkpoints == [(1, "copy_file", "pending"), (1, "copy_file", "rejected")]


def test_legacy_file_graph_stop_during_output_hash_keeps_write_unverified(tmp_path, monkeypatch):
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
    nodes = parse_model_graph({"nodes": [
        {"key": "copy", "tool": "copy_file", "source": "source.txt",
         "destination_folder": "out"},
    ]})
    checkpoints, recorded = [], []

    state, _ = execute_graph(
        nodes, files, lambda *_: None,
        lambda ordinal, tool, status: checkpoints.append((ordinal, tool, status)) or True,
        permitted=lambda: True, cancelled=lambda: stopped[0],
        record_result=lambda *args: recorded.append(args) or True,
    )

    assert state == "unverified"
    assert (root / "source.txt").is_file()
    assert (root / "out" / "source.txt").is_file()
    assert checkpoints == [(1, "copy_file", "pending"), (1, "copy_file", "unknown")]
    assert recorded == []


@pytest.mark.parametrize("mixed", [False, True])
@pytest.mark.parametrize("conflict", ["pending", "unknown"])
def test_late_mutation_blocks_graph_write_at_dispatch(tmp_path, mixed, conflict):
    from yaa_lite.agent.workflow_graph import execute_mixed_workflow_graph
    from yaa_lite.storage.db import ChatDB

    files = _files(tmp_path)
    (files.root / "report.txt").write_text("original")
    db = ChatDB(tmp_path / "ledger.db")
    session = db.create_session("hammer")
    nodes = _mixed_workflow_nodes() if mixed else _copy_into_created_folder()
    start = db.start_mixed_workflow_run if mixed else db.start_file_action_graph_run
    run = start(session, nodes)
    assert run is not None
    other = ChatDB(db.path)
    competing = other.start_desktop_run(session)
    assert other.checkpoint_desktop_step(competing, 1, "move_file", "pending")
    if conflict == "unknown":
        assert other.checkpoint_desktop_step(competing, 1, "move_file", "unknown")

    def checkpoint(*args):
        return db.checkpoint_desktop_step(run, *args)

    reads = []
    if mixed:
        state, _ = execute_mixed_workflow_graph(
            nodes, files, reads.append, lambda *_: None, checkpoint,
            permitted=lambda: True, cancelled=lambda: False,
            record_result=lambda *_: pytest.fail("Unexpected write receipt"))
        assert reads == ["list_windows"]
        assert state == "unverified"
    else:
        state, _ = execute_graph(nodes, files, lambda *_: None, checkpoint,
                                 permitted=lambda: True, cancelled=lambda: False)
        assert state == "failed"
    assert not (files.root / "archive").exists()
    assert db.unresolved_desktop_mutation(session)["run_id"] == competing
    assert db.get_desktop_run(session, run)["steps"][int(mixed)]["state"] == "planned"


def test_move_reconciliation_rejects_parent_replaced_during_source_check(tmp_path, monkeypatch):
    from pathlib import Path
    from yaa_lite.remote.file_action_graph import capture_reconciled_output

    files = _files(tmp_path)
    stage = files.root / "stage"
    stage.mkdir()
    destination = files.root / "archive"
    destination.mkdir()
    (destination / "report.txt").write_bytes(b"original")
    node, = parse_model_graph({"nodes": [
        {"key": "move", "tool": "move_file", "source": "stage/report.txt",
         "destination_folder": "archive"}
    ]})
    original_stat = Path.stat

    def replace_directory(path, *args, **kwargs):
        if path == stage / "report.txt" and not kwargs.get("follow_symlinks", True):
            stage.rename(files.root / "previous")
            stage.mkdir()
        return original_stat(path, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", replace_directory)
    with pytest.raises(ValueError, match="source directory"):
        capture_reconciled_output(files, node, {"move": "archive/report.txt"}, {})
