from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import agent
from job_store import transaction


class StorageLifetime(unittest.TestCase):
    def test_commit_rollback_and_read_only_close(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory).resolve() / "jobs.sqlite"
            with transaction(path) as writer:
                writer.execute("CREATE TABLE items(value)")
                writer.execute("INSERT INTO items VALUES(1)")
            with self.assertRaises(RuntimeError):
                with transaction(path) as interrupted:
                    interrupted.execute("INSERT INTO items VALUES(2)")
                    raise RuntimeError("Stopped")
            with transaction(path.as_uri()+"?mode=ro",uri=True) as reader:
                self.assertEqual(reader.execute("SELECT value FROM items").fetchall(),[(1,)])
            for db in (writer, interrupted, reader):
                with self.assertRaises(sqlite3.ProgrammingError):
                    db.execute("SELECT 1")

    def test_idle_poll_closes_even_when_connections_remain_referenced(self):
        connect = sqlite3.connect
        held = []

        def track(*args, **kwargs):
            held.append(connect(*args, **kwargs))
            return held[-1]

        with tempfile.TemporaryDirectory() as directory, patch.object(
                agent,"DB",str(Path(directory)/"jobs.sqlite")), patch("job_store.sqlite3.connect",track):
            agent.init()
            for _ in range(250):
                self.assertFalse(agent.process())
            self.assertGreaterEqual(len(held),250)
            for db in held:
                with self.assertRaises(sqlite3.ProgrammingError):
                    db.execute("SELECT 1")
