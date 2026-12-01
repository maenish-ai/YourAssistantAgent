#!/usr/bin/env python3
"""Retain the six newest Windows/Android CI runs for the development branch.

Only the two required build workflows are considered. Runs on main and all
other branches are left untouched. Active runs are never deleted.
"""
from __future__ import annotations

import json
import os
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

EXPECTED_REPOSITORY = "maenish-ai/YourAssistantAgent"
TARGET_BRANCH = "codex/cognitive-development"
REQUIRED_WORKFLOW_PATHS = {
    ".github/workflows/build-windows.yml",
    ".github/workflows/build-android.yml",
}
ACTIVE_STATUSES = {"queued", "in_progress", "waiting", "requested", "pending"}
API_ROOT = "https://api.github.com"
RETAIN_COUNT = 6


def _request(url: str, token: str, method: str = "GET"):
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
    with urlopen(request, timeout=30) as response:
        body = response.read()
    return json.loads(body.decode("utf-8")) if body else None


def list_required_runs(repository: str, branch: str, token: str):
    runs = []
    page = 1
    while True:
        query = urlencode({"branch": branch, "per_page": 100, "page": page})
        url = f"{API_ROOT}/repos/{repository}/actions/runs?{query}"
        payload = _request(url, token)
        batch = payload.get("workflow_runs", []) if isinstance(payload, dict) else []
        runs.extend(
            run for run in batch
            if run.get("head_branch") == branch
            and run.get("path") in REQUIRED_WORKFLOW_PATHS
        )
        if len(batch) < 100:
            break
        page += 1
    return runs


def select_runs_to_delete(runs, branch: str = TARGET_BRANCH, keep: int = RETAIN_COUNT):
    """Return completed, obsolete runs; retain the newest N and every active run."""
    relevant = [
        run for run in runs
        if run.get("head_branch") == branch
        and run.get("path") in REQUIRED_WORKFLOW_PATHS
        and run.get("id") is not None
    ]
    relevant.sort(
        key=lambda run: (str(run.get("created_at") or ""), int(run["id"])),
        reverse=True,
    )
    keep_ids = {int(run["id"]) for run in relevant[:keep]}
    keep_ids.update(
        int(run["id"]) for run in relevant
        if run.get("status") in ACTIVE_STATUSES
    )
    return [
        run for run in relevant
        if run.get("status") == "completed" and int(run["id"]) not in keep_ids
    ]


def main() -> int:
    repository = os.environ.get("GITHUB_REPOSITORY", "")
    branch = os.environ.get("YAA_CI_BRANCH", "")
    token = os.environ.get("GITHUB_TOKEN", "")
    if repository != EXPECTED_REPOSITORY:
        raise SystemExit(f"Refusing cleanup for unexpected repository: {repository!r}")
    if branch != TARGET_BRANCH:
        print(f"Skipping retention cleanup for branch {branch!r}; no runs were changed.")
        return 0
    if not token:
        raise SystemExit("GITHUB_TOKEN is required for workflow-run cleanup.")

    runs = list_required_runs(repository, branch, token)
    runs.sort(
        key=lambda run: (str(run.get("created_at") or ""), int(run.get("id") or 0)),
        reverse=True,
    )
    obsolete = select_runs_to_delete(runs, branch=branch, keep=RETAIN_COUNT)
    keep_ids = {int(run["id"]) for run in runs[:RETAIN_COUNT] if run.get("id") is not None}
    keep_ids.update(
        int(run["id"]) for run in runs
        if run.get("status") in ACTIVE_STATUSES and run.get("id") is not None
    )

    deleted = 0
    for run in obsolete:
        run_id = int(run["id"])
        url = f"{API_ROOT}/repos/{repository}/actions/runs/{run_id}"
        try:
            _request(url, token, method="DELETE")
            deleted += 1
            print(f"Deleted obsolete run {run_id} ({run.get('name', 'workflow')}).")
        except HTTPError as error:
            if error.code == 404:
                print(f"Run {run_id} was already deleted; continuing.")
                continue
            raise

    print(
        f"Retention complete for {branch}: {len(keep_ids)} run(s) retained "
        f"(six newest plus any active runs); {deleted} obsolete completed run(s) deleted."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
