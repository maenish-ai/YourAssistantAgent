from scripts.cleanup_workflow_runs import (
    REQUIRED_WORKFLOW_PATHS,
    TARGET_BRANCH,
    select_runs_to_delete,
    select_runs_to_keep,
)


def _run(run_id, created_at, *, status="completed", branch=TARGET_BRANCH,
         path=".github/workflows/build-windows.yml"):
    return {
        "id": run_id,
        "created_at": created_at,
        "status": status,
        "head_branch": branch,
        "path": path,
        "conclusion": "success",
    }


def test_retention_keeps_six_newest_required_runs_and_preserves_active_runs():
    runs = [
        _run(i, f"2026-11-30T00:00:{i:02d}Z")
        for i in range(1, 9)
    ]
    runs.append(_run(99, "2026-11-01T00:00:00Z", status="in_progress"))

    obsolete = select_runs_to_delete(runs)

    assert {run["id"] for run in obsolete} == {1, 2}


def test_retention_ignores_other_branches_and_unrelated_workflows():
    runs = [
        _run(i, f"2026-11-30T00:00:{i:02d}Z")
        for i in range(1, 9)
    ]
    runs.append(_run(100, "2026-12-01T00:00:00Z", branch="main"))
    runs.append(_run(
        101, "2026-12-01T00:00:01Z",
        path=".github/workflows/release.yml",
    ))

    obsolete = select_runs_to_delete(runs)

    assert {run["id"] for run in obsolete} == {1, 2}
    assert REQUIRED_WORKFLOW_PATHS == {
        ".github/workflows/build-windows.yml",
        ".github/workflows/build-android.yml",
    }



def test_cancelled_runs_do_not_consume_the_six_retained_slots():
    runs = [
        _run(i, f"2026-11-30T00:00:{i:02d}Z")
        for i in range(1, 7)
    ]
    runs.append(_run(
        99, "2026-12-01T00:00:00Z", status="completed",
    ))
    runs[-1]["conclusion"] = "cancelled"

    assert select_runs_to_keep(runs) == {1, 2, 3, 4, 5, 6}
    assert {run["id"] for run in select_runs_to_delete(runs)} == {99}



def test_new_active_run_counts_toward_the_six_retained_runs():
    runs = [
        _run(i, f"2026-11-30T00:00:{i:02d}Z")
        for i in range(1, 7)
    ]
    runs.append(_run(
        99, "2026-12-01T00:00:00Z", status="in_progress",
    ))

    assert select_runs_to_keep(runs) == {2, 3, 4, 5, 6, 99}
    assert {run["id"] for run in select_runs_to_delete(runs)} == {1}
