from scripts.cleanup_workflow_runs import (
    REQUIRED_WORKFLOW_PATHS,
    select_runs_to_delete,
    select_runs_to_keep,
)


WINDOWS = ".github/workflows/build-windows.yml"
ANDROID = ".github/workflows/build-android.yml"
SECURITY = ".github/workflows/security-audit.yml"


def _run(run_id, created_at, *, status="completed", branch="codex/cognitive-development",
         path=WINDOWS, conclusion="success", name=None):
    if name is None:
        name = {
            WINDOWS: "Build Windows Setup",
            ANDROID: "Build Android Companion",
            SECURITY: "Security and Workflow Validation",
        }.get(path, "Unrelated workflow")
    return {
        "id": run_id,
        "name": name,
        "created_at": created_at,
        "status": status,
        "head_branch": branch,
        "path": path,
        "conclusion": conclusion,
    }


def test_retention_keeps_exactly_newest_windows_and_android_runs_independently():
    runs = [
        _run(1, "2026-11-30T00:00:01Z", path=WINDOWS),
        _run(2, "2026-11-30T00:00:02Z", path=ANDROID),
        _run(3, "2026-11-30T00:00:03Z", path=WINDOWS),
        _run(4, "2026-11-30T00:00:04Z", path=ANDROID),
        _run(5, "2026-11-30T00:00:05Z", path=WINDOWS),
    ]

    assert select_runs_to_keep(runs) == {4, 5}
    assert {run["id"] for run in select_runs_to_delete(runs)} == {1, 2, 3}


def test_retention_considers_all_branches_but_ignores_unrelated_workflows():
    runs = [
        _run(1, "2026-11-30T00:00:01Z", branch="codex/cognitive-development", path=WINDOWS),
        _run(2, "2026-11-30T00:00:02Z", branch="codex/cognitive-development", path=ANDROID),
        _run(3, "2026-12-01T00:00:03Z", branch="main", path=WINDOWS),
        _run(4, "2026-12-01T00:00:04Z", branch="release", path=ANDROID),
        _run(99, "2026-12-02T00:00:00Z", branch="main", path=".github/workflows/release.yml"),
    ]

    assert select_runs_to_keep(runs) == {3, 4}
    assert {run["id"] for run in select_runs_to_delete(runs)} == {1, 2}
    assert REQUIRED_WORKFLOW_PATHS == {WINDOWS, ANDROID}


def test_cancelled_runs_count_as_completed_workflow_runs():
    runs = [
        _run(1, "2026-11-30T00:00:01Z", path=WINDOWS),
        _run(2, "2026-11-30T00:00:02Z", path=ANDROID),
        _run(99, "2026-12-01T00:00:00Z", path=WINDOWS, conclusion="cancelled"),
        _run(100, "2026-12-01T00:00:01Z", path=ANDROID, conclusion="cancelled"),
    ]

    assert select_runs_to_keep(runs) == {1, 2, 99, 100}
    assert select_runs_to_delete(runs) == []


def test_newest_active_run_is_kept_and_older_active_runs_are_never_deleted():
    runs = [
        _run(1, "2026-11-30T00:00:01Z", path=WINDOWS),
        _run(2, "2026-11-30T00:00:02Z", path=ANDROID),
        _run(3, "2026-11-30T00:00:03Z", path=WINDOWS, status="in_progress"),
        _run(4, "2026-11-29T00:00:00Z", path=ANDROID, status="in_progress"),
    ]

    assert select_runs_to_keep(runs) == {1, 2, 3, 4}
    assert select_runs_to_delete(runs) == []


def test_retention_preserves_success_failure_and_active_attempt_for_each_platform():
    runs = [
        _run(1, "2026-11-30T00:00:01Z", path=WINDOWS, conclusion="success"),
        _run(2, "2026-12-01T00:00:01Z", path=WINDOWS, conclusion="failure"),
        _run(3, "2026-12-02T00:00:01Z", path=WINDOWS, status="in_progress", conclusion=""),
        _run(4, "2026-11-29T00:00:01Z", path=WINDOWS, conclusion="failure"),
        _run(5, "2026-11-30T00:00:02Z", path=ANDROID, conclusion="success"),
        _run(6, "2026-12-01T00:00:02Z", path=ANDROID, conclusion="cancelled"),
    ]

    assert select_runs_to_keep(runs) == {1, 2, 3, 5, 6}
    assert {run["id"] for run in select_runs_to_delete(runs)} == {4}


def test_malformed_workflow_file_runs_are_deleted_not_retained_as_failures():
    runs = [
        _run(1, "2026-12-02T00:00:01Z", path=WINDOWS, conclusion="success"),
        _run(2, "2026-12-02T00:00:02Z", path=ANDROID, conclusion="success"),
        # GitHub names a workflow parse failure after its YAML path and creates
        # no jobs. It must not occupy the one retained diagnostic-failure slot.
        _run(3, "2026-12-03T00:00:01Z", path=WINDOWS, conclusion="failure", name=WINDOWS),
        _run(4, "2026-12-03T00:00:02Z", path=ANDROID, conclusion="failure", name=ANDROID),
    ]

    assert select_runs_to_keep(runs) == {1, 2}
    assert {run["id"] for run in select_runs_to_delete(runs)} == {3, 4}


def test_retired_security_workflow_runs_are_removed_after_checks_move_to_windows():
    runs = [
        _run(1, "2026-12-02T00:00:01Z", path=WINDOWS, conclusion="success"),
        _run(2, "2026-12-02T00:00:02Z", path=ANDROID, conclusion="success"),
        _run(3, "2026-12-03T00:00:01Z", path=SECURITY, conclusion="success"),
        _run(4, "2026-12-03T00:00:02Z", path=SECURITY, conclusion="failure"),
        _run(5, "2026-12-03T00:00:03Z", path=SECURITY, status="in_progress", conclusion=""),
    ]

    assert select_runs_to_keep(runs) == {1, 2}
    assert {run["id"] for run in select_runs_to_delete(runs)} == {3, 4}
