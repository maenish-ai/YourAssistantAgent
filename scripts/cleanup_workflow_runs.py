#!/usr/bin/env python3
"""Retain required CI evidence and remove obsolete workflow-run history.

On main, clean completed push history separately per platform and preserve build evidence.
On the development branch, across the current workflows (Windows, Android and exact-checkout bootstrap), keep
the newest successful run per workflow, then fill a six-run evidence window with
the newest completed non-success runs. Every active run is always preserved. An active run whose required build/test/security jobs have all passed
is treated as the newest success for retention, even while its cleanup job is
finishing. This avoids retaining the previous green run as an unnecessary duplicate.
Workflow-parse failures and older completed duplicates are deleted. Completed runs
from the retired standalone security workflow are also deleted now that its checks
run inside the Windows workflow. Active runs are never deleted; all runs on other branches, fork repositories and unrelated workflows are outside this cleanup job's ownership. The newest successful bootstrap is retained because it carries the exact Git bundle and pinned offline wheelhouse. Active runs may temporarily take the retained total above six.
"""
from __future__ import annotations

import base64
import re
import json
import os
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

EXPECTED_REPOSITORY = "maenish-ai/YourAssistantAgent"
DEVELOPMENT_BRANCH = "codex/cognitive-development"
BOOTSTRAP_WORKFLOW_PATH = ".github/workflows/bootstrap-development-checkout.yml"
REQUIRED_WORKFLOW_PATHS = {
    ".github/workflows/build-windows.yml",
    ".github/workflows/build-android.yml",
    BOOTSTRAP_WORKFLOW_PATH,
}
OBSOLETE_WORKFLOW_PATHS = {
    ".github/workflows/security-audit.yml",
}
TRACKED_WORKFLOW_PATHS = REQUIRED_WORKFLOW_PATHS | OBSOLETE_WORKFLOW_PATHS
EXPECTED_WORKFLOW_NAMES = {
    ".github/workflows/build-windows.yml": "Build Windows Setup",
    ".github/workflows/build-android.yml": "Build Android Companion",
    BOOTSTRAP_WORKFLOW_PATH: "Bootstrap exact development checkout",
}
REQUIRED_JOB_NAMES = {
    ".github/workflows/build-windows.yml": (
        "Build Windows v6.0.0",
        "Windows reinstall and profile preservation",
        "Windows 5.2 upgrade and encrypted migration",
        "Dependency and static security checks",
    ),
    ".github/workflows/build-android.yml": ("Build Android companion",),
    BOOTSTRAP_WORKFLOW_PATH: ("Export exact Git checkout bundle",),
}
API_ROOT = "https://api.github.com"


def _request(url: str, token: str, method: str = "GET"):
    """Make a GitHub API request with bounded retries for transient failures."""
    for attempt in range(6):
        request = Request(
            url,
            method=method,
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {token}",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "YourAssistantAgent-CI-retention",
            },
        )
        try:
            with urlopen(request, timeout=30) as response:
                body = response.read()
            return json.loads(body.decode("utf-8")) if body else None
        except HTTPError as error:
            retry_after = error.headers.get("Retry-After") if error.headers else None
            rate_limited = (
                error.code == 403 and error.headers
                and (retry_after or error.headers.get("X-RateLimit-Remaining") == "0")
            )
            if error.code not in {429, 500, 502, 503, 504} and not rate_limited:
                raise
            if attempt == 5:
                raise
            try:
                delay = min(60, max(1, int(retry_after))) if retry_after else min(30, 2 ** attempt)
            except (TypeError, ValueError):
                delay = min(30, 2 ** attempt)
            print(f"GitHub API returned HTTP {error.code}; retrying in {delay}s.")
            time.sleep(delay)
        except URLError as error:
            if attempt == 5:
                raise
            delay = min(30, 2 ** attempt)
            print(f"GitHub API connection error ({error.reason}); retrying in {delay}s.")
            time.sleep(delay)
    raise RuntimeError("GitHub API request exhausted its retry attempts.")


def _is_managed_run(run: dict) -> bool:
    """Return whether a run belongs to this repository's development branch."""
    head_repository = run.get("head_repository")
    return (
        run.get("head_branch") == DEVELOPMENT_BRANCH
        and isinstance(head_repository, dict)
        and head_repository.get("full_name") == EXPECTED_REPOSITORY
    )


def list_required_runs(repository: str, token: str):
    """Fetch every page, but manage only this repository's development-branch runs."""
    runs = []
    page = 1
    while True:
        query = urlencode({"per_page": 100, "page": page})
        url = f"{API_ROOT}/repos/{repository}/actions/runs?{query}"
        payload = _request(url, token)
        batch = payload.get("workflow_runs", []) if isinstance(payload, dict) else []
        runs.extend(
            run for run in batch
            if run.get("path") in TRACKED_WORKFLOW_PATHS
            and run.get("id") is not None
            and _is_managed_run(run)
        )
        if len(batch) < 100:
            break
        page += 1
    return runs


def promote_active_runs_with_green_required_jobs(runs, jobs_by_run):
    """Classify active runs as successful for retention when their required jobs passed.

    This adds an in-memory evidence marker only; it never rewrites the run's
    actual status or conclusion. A run remains active and is therefore ineligible
    for deletion even when its required build/test/security jobs have passed. Its
    green evidence may replace an older successful baseline in the success slot.
    """
    for run in runs:
        if run.get("status") == "completed":
            continue
        if not _is_managed_run(run):
            continue
        workflow_path = run.get("path")
        required_names = REQUIRED_JOB_NAMES.get(workflow_path, ())
        jobs = jobs_by_run.get(int(run["id"]), ())
        if required_names and all(
            any(
                job.get("name") == name
                and job.get("status") == "completed"
                and job.get("conclusion") == "success"
                for job in jobs
            )
            for name in required_names
        ):
            run["_required_jobs_green"] = True
    return runs


def select_runs_to_keep(runs):
    """Keep the six-run evidence window plus every active run, scoped to this branch."""
    keep_ids = set()
    matching_by_workflow = {}
    for workflow_path in REQUIRED_WORKFLOW_PATHS:
        matching = [
            run for run in runs
            if run.get("path") == workflow_path
            and run.get("name") == EXPECTED_WORKFLOW_NAMES[workflow_path]
            and run.get("id") is not None
            and _is_managed_run(run)
        ]
        matching_by_workflow[workflow_path] = matching
        green = [
            run for run in matching
            if (run.get("status") == "completed" and run.get("conclusion") == "success")
            or run.get("_required_jobs_green") is True
        ]
        if green:
            newest = max(
                green,
                key=lambda run: (str(run.get("created_at") or ""), int(run["id"])),
            )
            keep_ids.add(int(newest["id"]))

    # Never delete an active run, even if that means temporarily exceeding six.
    keep_ids.update(
        int(run["id"])
        for run in runs
        if run.get("id") is not None
        and run.get("status") != "completed"
        and _is_managed_run(run)
        and run.get("path") in REQUIRED_WORKFLOW_PATHS
        and run.get("name") == EXPECTED_WORKFLOW_NAMES[run["path"]]
    )

    # Fill the remaining evidence slots with the newest completed non-success
    # runs across all required workflows. Green baselines and active runs win.
    diagnostics = [
        run for workflow_runs in matching_by_workflow.values()
        for run in workflow_runs
        if run.get("status") == "completed"
        and run.get("conclusion") != "success"
        and int(run["id"]) not in keep_ids
    ]
    diagnostics.sort(
        key=lambda run: (str(run.get("created_at") or ""), int(run["id"])),
        reverse=True,
    )
    for run in diagnostics:
        if len(keep_ids) >= 6:
            break
        keep_ids.add(int(run["id"]))
    return keep_ids


def select_runs_to_delete(runs):
    """Return only development-branch duplicates and retired-security runs."""
    keep_ids = select_runs_to_keep(runs)
    return [
        run for run in runs
        if run.get("status") == "completed"
        and _is_managed_run(run)
        and (
            run.get("path") in OBSOLETE_WORKFLOW_PATHS
            or (
                run.get("path") in REQUIRED_WORKFLOW_PATHS
                and int(run["id"]) not in keep_ids
                and not (
                    run.get("path") == BOOTSTRAP_WORKFLOW_PATH
                    and run.get("head_branch") != DEVELOPMENT_BRANCH
                )
            )
        )
    ]


def _main_candidate(run, path, current_id):
    return (
        path in REQUIRED_WORKFLOW_PATHS - {BOOTSTRAP_WORKFLOW_PATH}
        and run.get("path") == path
        and run.get("name") == EXPECTED_WORKFLOW_NAMES[path]
        and run.get("head_branch") == "main" and run.get("event") == "push"
        and isinstance(run.get("head_repository"), dict)
        and run["head_repository"].get("full_name") == EXPECTED_REPOSITORY
        and run.get("status") == "completed"
        and run.get("conclusion") in {"success", "failure", "cancelled", "timed_out"}
        and type(run.get("id")) is int and 0 < run["id"] < current_id
    )


def published_runs(token):
    """Read live main, since the checkout of a queued job can predate a link update."""
    doc = _request(f"{API_ROOT}/repos/{EXPECTED_REPOSITORY}/contents/README.md?ref=main", token)
    if doc.get("encoding") != "base64":
        raise ValueError("Cannot verify published installers")
    raw = base64.b64decode("".join(doc["content"].split()), validate=True)
    if len(raw) != doc["size"]:
        raise ValueError("Incomplete README")
    prefix = re.escape(f"https://github.com/{EXPECTED_REPOSITORY}/actions/runs/")
    pins = {int(run) for run in re.findall(prefix + r"([1-9][0-9]*)/artifacts/[1-9][0-9]*[)]", raw.decode())}
    if len(pins) < 2:
        raise ValueError("Cannot verify both installer links")
    return pins


def cleanup_main(token, workflow, current_id):
    """Each platform cleans only its own older main pushes, after its jobs finish."""
    path = next((p for p, name in EXPECTED_WORKFLOW_NAMES.items() if name == workflow), None)
    if path not in REQUIRED_WORKFLOW_PATHS - {BOOTSTRAP_WORKFLOW_PATH} or current_id <= 0:
        raise ValueError("Unknown main workflow or run")
    base = f"{API_ROOT}/repos/{EXPECTED_REPOSITORY}/actions/runs"
    runs = {}
    page = 1
    while True:
        batch = _request(f"{base}?per_page=100&page={page}", token)["workflow_runs"]
        for run in batch:
            if run.get("head_sha") == "d6dbf38820cd10fe27b7da436ad1dd5244023aa6":
                continue  # Final archived build evidence
            if _main_candidate(run, path, current_id):
                runs[run["id"]] = run
        if len(batch) < 100:
            break
        page += 1

    keep = published_runs(token).intersection(runs)
    seen = set()
    have_artifact = False
    for identifier in sorted(runs, reverse=True):
        outcome = runs[identifier]["conclusion"]
        if outcome in {"success", "failure", "timed_out"} and outcome not in seen:
            keep.add(identifier)
            seen.add(outcome)
        if not have_artifact:
            artifacts = _request(f"{base}/{identifier}/artifacts?per_page=100", token)["artifacts"]
            if any(item.get("expired") is False for item in artifacts):
                have_artifact = True
                keep.add(identifier)

    deleted = []
    for identifier in sorted(runs.keys() - keep):
        url = f"{base}/{identifier}"
        try:
            # A rerun may have started since pagination. Never remove a new attempt.
            fresh = _request(url, token)
            if (not _main_candidate(fresh, path, current_id) or fresh["id"] != identifier
                    or fresh["run_attempt"] != runs[identifier]["run_attempt"]
                    or fresh["conclusion"] != runs[identifier]["conclusion"]):
                continue
            if identifier in published_runs(token):
                keep.add(identifier)
                continue
            _request(url, token, method="DELETE")
            deleted.append(identifier)
        except HTTPError as error:
            if error.code != 404:
                raise
    print(f"Main retention for {workflow}: protected {sorted(keep)}, deleted {deleted}")
    return 0


def main() -> int:
    repository = os.environ.get("GITHUB_REPOSITORY", "")
    token = os.environ.get("GITHUB_TOKEN", "")
    if repository != EXPECTED_REPOSITORY:
        raise SystemExit(f"Refusing cleanup for unexpected repository: {repository!r}")
    if not token:
        raise SystemExit("GITHUB_TOKEN is required for workflow-run cleanup.")

    if os.environ.get("GITHUB_REF") == "refs/heads/main":
        if os.environ.get("GITHUB_EVENT_NAME") != "push":
            raise SystemExit("Main cleanup requires a main push.")
        return cleanup_main(token, os.environ["GITHUB_WORKFLOW"], int(os.environ["GITHUB_RUN_ID"]))

    runs = list_required_runs(repository, token)
    jobs_by_run = {}
    for run in runs:
        if run.get("status") == "completed":
            continue
        run_id = int(run["id"])
        url = f"{API_ROOT}/repos/{repository}/actions/runs/{run_id}/jobs?per_page=100&filter=latest"
        try:
            payload = _request(url, token)
            jobs_by_run[run_id] = payload.get("jobs", []) if isinstance(payload, dict) else []
        except Exception as error:
            # A run whose jobs cannot be inspected remains active and is never deleted.
            print(f"Could not inspect active run {run_id}; preserving it: {error}")
    promote_active_runs_with_green_required_jobs(runs, jobs_by_run)
    keep_ids = select_runs_to_keep(runs)
    obsolete = select_runs_to_delete(runs)

    deleted = 0
    for run in obsolete:
        run_id = int(run["id"])
        url = f"{API_ROOT}/repos/{repository}/actions/runs/{run_id}"
        try:
            _request(url, token, method="DELETE")
            deleted += 1
            print(f"Deleted obsolete run {run_id} ({run.get('name', 'workflow')}, branch {run.get('head_branch', 'unknown')}).")
        except HTTPError as error:
            if error.code == 404:
                print(f"Run {run_id} was already deleted; continuing.")
                continue
            raise

    print(
        f"Retention complete: {len(keep_ids)} protected run(s) retained "
        f"(latest green evidence, latest completed non-success, and unfinished active runs); "
        f"{deleted} older completed run(s) deleted."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
