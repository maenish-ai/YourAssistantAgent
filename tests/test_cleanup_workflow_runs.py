import scripts.cleanup_workflow_runs as cleanup
from scripts.cleanup_workflow_runs import (
    REQUIRED_WORKFLOW_PATHS,
    promote_active_runs_with_green_required_jobs,
    select_runs_to_delete,
    select_runs_to_keep,
)


WINDOWS = ".github/workflows/build-windows.yml"
ANDROID = ".github/workflows/build-android.yml"
SECURITY = ".github/workflows/security-audit.yml"
BOOTSTRAP = ".github/workflows/bootstrap-development-checkout.yml"


def _run(run_id, created_at, *, status="completed", branch="codex/cognitive-development",
         path=WINDOWS, conclusion="success", name=None, head_repo="maenish-ai/YourAssistantAgent"):
    if name is None:
        name = {
            WINDOWS: "Build Windows Setup",
            ANDROID: "Build Android Companion",
            SECURITY: "Security and Workflow Validation",
            BOOTSTRAP: "Bootstrap exact development checkout",
        }.get(path, "Unrelated workflow")
    return {
        "id": run_id,
        "name": name,
        "created_at": created_at,
        "status": status,
        "head_branch": branch,
        "head_repository": {"full_name": head_repo},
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


def test_api_run_listing_filters_every_workflow_to_development_branch_and_repo(monkeypatch):
    runs = [
        _run(1, "2026-12-07T00:00:01Z", branch="codex/cognitive-development", path=WINDOWS),
        _run(2, "2026-12-07T00:00:02Z", branch="main", path=WINDOWS),
        _run(3, "2026-12-07T00:00:03Z", branch="release", path=ANDROID),
        _run(4, "2026-12-07T00:00:04Z", branch="main", path=SECURITY),
        _run(5, "2026-12-07T00:00:05Z", branch="codex/cognitive-development", path=WINDOWS,
             head_repo="someone-fork/YourAssistantAgent"),
    ]
    monkeypatch.setattr(cleanup, "_request", lambda url, token: {"workflow_runs": runs})

    selected = cleanup.list_required_runs("maenish-ai/YourAssistantAgent", "test-token")

    assert [run["id"] for run in selected] == [1]


def test_retention_is_scoped_to_development_branch_and_preserves_other_branches():
    runs = [
        _run(1, "2026-11-30T00:00:01Z", branch="codex/cognitive-development", path=WINDOWS),
        _run(2, "2026-11-30T00:00:02Z", branch="codex/cognitive-development", path=ANDROID),
        _run(5, "2026-11-30T00:00:03Z", branch="codex/cognitive-development", path=WINDOWS),
        _run(3, "2026-12-01T00:00:03Z", branch="main", path=WINDOWS),
        _run(4, "2026-12-01T00:00:04Z", branch="release", path=ANDROID),
        _run(99, "2026-12-02T00:00:00Z", branch="main", path=".github/workflows/release.yml"),
        _run(100, "2026-12-02T00:00:01Z", branch="release", path=SECURITY),
        _run(101, "2026-12-02T00:00:02Z", branch="codex/cognitive-development", path=WINDOWS,
             head_repo="someone-fork/YourAssistantAgent"),
    ]

    # The cleanup job owns only development-branch evidence from this repository.
    assert select_runs_to_keep(runs) == {2, 5}
    assert {run["id"] for run in select_runs_to_delete(runs)} == {1}
    assert 101 not in {run["id"] for run in select_runs_to_delete(runs)}
    assert REQUIRED_WORKFLOW_PATHS == {WINDOWS, ANDROID, BOOTSTRAP}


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

    # The six-run evidence window retains all three newest diagnostics here.
    assert select_runs_to_keep(runs) == {1, 2, 3, 4, 5, 6}
    assert select_runs_to_delete(runs) == []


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



def test_bootstrap_retains_latest_exact_checkout_and_deletes_old_bundles():
    runs = [
        _run(10, "2026-12-05T00:00:01Z", path=BOOTSTRAP),
        _run(11, "2026-12-06T00:00:01Z", path=BOOTSTRAP),
        _run(12, "2026-12-06T12:00:01Z", path=BOOTSTRAP, conclusion="failure"),
        _run(13, "2026-12-07T00:00:01Z", path=BOOTSTRAP, status="in_progress", conclusion=""),
        _run(20, "2026-12-07T00:00:02Z", path=WINDOWS),
        _run(21, "2026-12-07T00:00:03Z", path=ANDROID),
    ]

    assert select_runs_to_keep(runs) == {11, 12, 13, 20, 21}
    assert {run["id"] for run in select_runs_to_delete(runs)} == {10}


def test_bootstrap_failed_run_does_not_displace_last_successful_checkout():
    runs = [
        _run(1, "2026-12-06T00:00:01Z", path=BOOTSTRAP),
        _run(2, "2026-12-07T00:00:01Z", path=BOOTSTRAP, conclusion="failure"),
    ]

    assert select_runs_to_keep(runs) == {1, 2}
    assert select_runs_to_delete(runs) == []



def test_bootstrap_runs_on_other_branches_are_not_managed_or_deleted():
    runs = [
        _run(1, "2026-12-06T00:00:01Z", path=BOOTSTRAP),
        _run(2, "2026-12-07T00:00:01Z", path=BOOTSTRAP, branch="main"),
        _run(3, "2026-12-07T00:00:02Z", path=WINDOWS),
        _run(4, "2026-12-07T00:00:03Z", path=ANDROID),
    ]

    assert select_runs_to_keep(runs) == {1, 3, 4}
    assert {run["id"] for run in select_runs_to_delete(runs)} == set()



def test_active_platform_runs_with_green_required_jobs_replace_old_successes():
    runs = [
        _run(1, "2026-12-06T00:00:01Z", path=WINDOWS),
        _run(2, "2026-12-07T00:00:01Z", path=WINDOWS, status="in_progress", conclusion=""),
        _run(3, "2026-12-06T00:00:02Z", path=ANDROID),
        _run(4, "2026-12-07T00:00:02Z", path=ANDROID, status="in_progress", conclusion=""),
        _run(5, "2026-12-06T00:00:03Z", path=BOOTSTRAP),
        _run(6, "2026-12-07T00:00:03Z", path=BOOTSTRAP, status="in_progress", conclusion=""),
    ]
    jobs = {
        2: [
            {"name": "Windows 5.2 upgrade and encrypted migration", "status": "completed", "conclusion": "success"},
            {"name": "Windows reinstall and profile preservation", "status": "completed", "conclusion": "success"},
            {"name": "Build Windows v6.0.0", "status": "completed", "conclusion": "success"},
            {"name": "Dependency and static security checks", "status": "completed", "conclusion": "success"},
        ],
        4: [{"name": "Build Android companion", "status": "completed", "conclusion": "success"}],
        6: [{"name": "Export exact Git checkout bundle", "status": "completed", "conclusion": "success"}],
    }

    promote_active_runs_with_green_required_jobs(runs, jobs)

    assert {run["id"] for run in runs if run.get("_required_jobs_green")} == {2, 4, 6}
    assert all(run["status"] == "in_progress" and run["conclusion"] == "" for run in runs if run["id"] in {2, 4, 6})
    assert select_runs_to_keep(runs) == {2, 4, 6}
    assert {run["id"] for run in select_runs_to_delete(runs)} == {1, 3, 5}


def test_active_windows_run_is_not_promoted_until_both_build_and_security_pass():
    runs = [
        _run(1, "2026-12-06T00:00:01Z", path=WINDOWS),
        _run(2, "2026-12-07T00:00:01Z", path=WINDOWS, status="in_progress", conclusion=""),
    ]
    jobs = {
        2: [
            {"name": "Windows 5.2 upgrade and encrypted migration", "status": "completed", "conclusion": "success"},
            {"name": "Windows reinstall and profile preservation", "status": "completed", "conclusion": "success"},
            {"name": "Build Windows v6.0.0", "status": "completed", "conclusion": "success"},
            {"name": "Dependency and static security checks", "status": "completed", "conclusion": "failure"},
        ]
    }

    promote_active_runs_with_green_required_jobs(runs, jobs)

    assert runs[1]["status"] == "in_progress"
    assert select_runs_to_keep(runs) == {1, 2}
    assert select_runs_to_delete(runs) == []


def test_green_active_run_on_another_branch_is_never_deleted():
    runs = [
        _run(1, "2026-12-07T07:00:00Z", path=WINDOWS, status="in_progress", conclusion="", branch="main"),
        _run(2, "2026-12-07T08:00:00Z", path=WINDOWS, conclusion="success", branch="codex/cognitive-development"),
        _run(3, "2026-12-07T08:00:01Z", path=ANDROID, conclusion="success"),
        _run(4, "2026-12-07T08:00:02Z", path=BOOTSTRAP, conclusion="success"),
    ]
    jobs = {
        1: [
            {"name": "Windows 5.2 upgrade and encrypted migration", "status": "completed", "conclusion": "success"},
            {"name": "Windows reinstall and profile preservation", "status": "completed", "conclusion": "success"},
            {"name": "Build Windows v6.0.0", "status": "completed", "conclusion": "success"},
            {"name": "Dependency and static security checks", "status": "completed", "conclusion": "success"},
        ]
    }

    promote_active_runs_with_green_required_jobs(runs, jobs)

    assert runs[0]["status"] == "in_progress"
    assert runs[0]["conclusion"] == ""
    assert "_required_jobs_green" not in runs[0]
    assert select_runs_to_keep(runs) == {2, 3, 4}
    assert select_runs_to_delete(runs) == []
    assert runs[0] not in select_runs_to_delete(runs)

def test_completed_evidence_window_is_capped_at_six_and_keeps_latest_green_per_workflow():
    runs = [
        _run(1, "2026-12-01T00:00:01Z", path=WINDOWS),
        _run(2, "2026-12-01T00:00:02Z", path=ANDROID),
        _run(3, "2026-12-01T00:00:03Z", path=BOOTSTRAP),
        _run(4, "2026-12-02T00:00:01Z", path=WINDOWS, conclusion="failure"),
        _run(5, "2026-12-02T00:00:02Z", path=ANDROID, conclusion="failure"),
        _run(6, "2026-12-02T00:00:03Z", path=BOOTSTRAP, conclusion="failure"),
        _run(7, "2026-12-03T00:00:01Z", path=WINDOWS, conclusion="cancelled"),
        _run(8, "2026-12-03T00:00:02Z", path=ANDROID, conclusion="failure"),
        _run(9, "2026-12-03T00:00:03Z", path=BOOTSTRAP, conclusion="failure"),
    ]

    assert select_runs_to_keep(runs) == {1, 2, 3, 7, 8, 9}
    assert {run["id"] for run in select_runs_to_delete(runs)} == {4, 5, 6}


def test_all_active_runs_are_preserved_even_when_the_six_run_window_is_full():
    runs = [
        _run(1, "2026-12-01T00:00:01Z", path=WINDOWS),
        _run(2, "2026-12-01T00:00:02Z", path=ANDROID),
        _run(3, "2026-12-01T00:00:03Z", path=BOOTSTRAP),
        _run(4, "2026-12-02T00:00:01Z", path=WINDOWS, conclusion="failure"),
        _run(5, "2026-12-02T00:00:02Z", path=ANDROID, conclusion="failure"),
        _run(6, "2026-12-02T00:00:03Z", path=BOOTSTRAP, conclusion="failure"),
        _run(7, "2026-12-04T00:00:01Z", path=WINDOWS, status="in_progress", conclusion=""),
    ]

    assert select_runs_to_keep(runs) == {1, 2, 3, 5, 6, 7}
    assert 4 in {run["id"] for run in select_runs_to_delete(runs)}
    assert 7 not in {run["id"] for run in select_runs_to_delete(runs)}




def test_preserve_previous_windows_evidence_while_reinstall_is_pending():
    runs = [
        _run(1, "2026-12-06T00:00:01Z", path=WINDOWS),
        _run(2, "2026-12-07T00:00:01Z", path=WINDOWS, status="in_progress", conclusion=""),
    ]
    jobs = {2: [
        {"name": "Build Windows v6.0.0", "status": "completed", "conclusion": "success"},
        {"name": "Dependency and static security checks", "status": "completed", "conclusion": "success"},
        {"name": "Windows reinstall and profile preservation", "status": "in_progress", "conclusion": ""},
        {"name": "Windows 5.2 upgrade and encrypted migration", "status": "completed", "conclusion": "success"},
    ]}
    promote_active_runs_with_green_required_jobs(runs, jobs)
    assert select_runs_to_keep(runs) == {1, 2}
    assert select_runs_to_delete(runs) == []

    jobs[2][-2].update(status="completed", conclusion="success")
    jobs[2][-1].update(status="completed", conclusion="failure")
    promote_active_runs_with_green_required_jobs(runs, jobs)
    assert select_runs_to_keep(runs) == {1, 2}
    assert select_runs_to_delete(runs) == []


def test_main_cleanup_preserves_baselines_artifacts_active_and_unrelated_runs(monkeypatch):
    def push(identifier, **options):
        options.setdefault("branch", "main")
        return dict(_run(identifier, "2026-12-29", **options), event="push", run_attempt=1)

    runs = [
        push(1), push(2, conclusion="failure"), push(3, conclusion="cancelled"),
        push(4), push(5, conclusion="failure"), push(6, status="in_progress"),
        push(7, path=ANDROID), push(8, path=BOOTSTRAP), push(9, branch="feature"),
        push(10, head_repo="other/YourAssistantAgent"), push(11, path=SECURITY),
        dict(push(12), event="workflow_dispatch"), push(13, name="Unexpected"),
        push(14, conclusion="cancelled"), push(15, conclusion="cancelled"),
        push(16, conclusion="cancelled"), push(17, conclusion="cancelled"),
    ]
    deleted = []

    def request(url, token, method="GET"):
        if "runs?" in url:
            return {"workflow_runs": runs}
        if "/artifacts?" in url:
            return {"artifacts": [{"expired": "/2/artifacts?" not in url}]}
        identifier = int(url.rsplit("/", 1)[1])
        if method == "DELETE":
            deleted.append(identifier)
            return
        fresh = runs[identifier - 1].copy()
        if identifier == 14:
            fresh["status"] = "queued"
        if identifier == 15:
            fresh["run_attempt"] += 1
        return fresh

    monkeypatch.setattr(cleanup, "_request", request)
    assert cleanup.cleanup_main("test", "Build Windows Setup", 16) == 0
    assert deleted == [1, 3]


def test_main_cleanup_pages_before_deletion_and_never_touches_development(monkeypatch):
    rows = [dict(_run(i, "2026-12-29", branch="main", path=ANDROID),
                 event="push", run_attempt=1) for i in range(1, 102)]
    pages, deleted = [], []

    def request(url, token, method="GET"):
        if "runs?" in url:
            assert not deleted
            page = int(url.split("page=")[-1])
            pages.append(page)
            return {"workflow_runs": rows[(page - 1) * 100:page * 100]}
        if "/artifacts?" in url:
            return {"artifacts": [{"expired": False}]}
        identifier = int(url.rsplit("/", 1)[1])
        if method == "DELETE":
            deleted.append(identifier)
        return rows[identifier - 1]

    monkeypatch.setattr(cleanup, "_request", request)
    monkeypatch.setenv("GITHUB_REPOSITORY", cleanup.EXPECTED_REPOSITORY)
    monkeypatch.setenv("GITHUB_TOKEN", "test")
    monkeypatch.setenv("GITHUB_REF", "refs/heads/main")
    monkeypatch.setenv("GITHUB_EVENT_NAME", "push")
    monkeypatch.setenv("GITHUB_WORKFLOW", "Build Android Companion")
    monkeypatch.setenv("GITHUB_RUN_ID", "102")
    assert cleanup.main() == 0
    assert pages == [1, 2] and deleted == list(range(1, 101))
