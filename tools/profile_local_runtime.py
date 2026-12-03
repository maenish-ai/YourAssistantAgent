"""Measure launcher self-test and a bounded synthetic ChatDB workload."""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import platform
import sqlite3
import statistics
import subprocess
import sys
import tempfile
from time import perf_counter

from yaa_lite.storage.db import ChatDB

ROOT = Path(__file__).resolve().parents[1]
STARTUP_SAMPLES = 5
QUERY_SAMPLES = 30
SESSION_COUNT = 25
MESSAGES_PER_SESSION = 40


def measure(operation):
    start = perf_counter()
    value = operation()
    return (perf_counter() - start) * 1000, value


def summarize(samples):
    ordered = sorted(samples)
    return {
        "samples": len(samples),
        "median_ms": round(statistics.median(ordered), 3),
        "p95_ms": round(ordered[math.ceil(len(ordered) * 0.95) - 1], 3),
    }


def profile(directory):
    env = {
        **os.environ,
        "XDG_CONFIG_HOME": str(directory / "config"),
        "XDG_DATA_HOME": str(directory / "data"),
        "APPDATA": str(directory / "appdata"),
        "LOCALAPPDATA": str(directory / "localappdata"),
        "YAA_CLOUD_DATA_DIR": str(directory / "data"),
    }
    startup_times = []
    for _ in range(STARTUP_SAMPLES):
        elapsed, _ = measure(lambda: subprocess.run(
            [sys.executable, str(ROOT / "launcher.py"), "--self-test"],
            cwd=directory, env=env, check=True, capture_output=True, timeout=30,
        ))
        startup_times.append(elapsed)

    path = directory / "benchmark.sqlite3"
    initialize, db = measure(lambda: ChatDB(path))
    sessions = [db.create_session("hammer", f"Synthetic session {index}")
                for index in range(SESSION_COUNT)]
    insert_times = []
    for session in sessions:
        for index in range(MESSAGES_PER_SESSION):
            message = f"Synthetic session {session} message {index}."
            if session == sessions[-1] and index == MESSAGES_PER_SESSION - 1:
                message += " unique-benchmark-marker"
            elapsed, _ = measure(lambda: db.add_message("user", message, "hammer", session))
            insert_times.append(elapsed)

    reads = []
    searches = []
    for _ in range(QUERY_SAMPLES):
        elapsed, recent = measure(lambda: db.recent_messages("hammer", limit=30, session_id=sessions[-1]))
        if len(recent) != 30 or "unique-benchmark-marker" not in recent[-1]["content"]:
            raise RuntimeError("Unexpected recent-message result")
        reads.append(elapsed)
        elapsed, found = measure(lambda: db.search_sessions("unique-benchmark-marker", limit=10))
        if [record["id"] for record in found] != [sessions[-1]]:
            raise RuntimeError("Unexpected session search result")
        searches.append(elapsed)

    reopen, db = measure(lambda: ChatDB(path))
    if db.get_session(sessions[-1]) is None:
        raise RuntimeError("Benchmark data was not persisted")
    return {
        "platform": platform.platform(),
        "python": platform.python_version(),
        "sqlite": sqlite3.sqlite_version,
        "launcher_self_test": summarize(startup_times),
        "database": {
            "sessions": SESSION_COUNT,
            "messages_per_session": MESSAGES_PER_SESSION,
            "initialize_ms": round(initialize, 3),
            "insert_message": summarize(insert_times),
            "read_30_messages": summarize(reads),
            "search_session_by_message": summarize(searches),
            "reopen_ms": round(reopen, 3),
        },
    }


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="yaa-local-profile-") as temporary:
        print(json.dumps(profile(Path(temporary)), indent=2))
