import tempfile
import unittest
from pathlib import Path

from artifact_store import ArtifactError, ArtifactStore


JOB = "12345678-1234-1234-1234-123456789abc"


class ArtifactStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = ArtifactStore(self.tmp.name)

    def test_save_read_manifest(self):
        record = self.store.save(JOB, "result.zip", b"zip data", "project")
        self.assertEqual(self.store.read(JOB, record["name"]), b"zip data")
        self.assertEqual(len(self.store.manifest(JOB)), 1)
        self.assertEqual(record["bytes"], 8)

    def test_deduplication(self):
        first = self.store.save(JOB, "one.zip", b"same", "project")
        second = self.store.save(JOB, "two.zip", b"same", "project")
        self.assertEqual(first["name"], second["name"])
        self.assertEqual(len(self.store.manifest(JOB)), 1)

    def test_reject_traversal_and_invalid_payloads(self):
        for name in ("../bad.zip", "a/b.zip", "file.exe", "bad name.zip"):
            with self.subTest(name=name), self.assertRaises(ArtifactError):
                self.store.save(JOB, name, b"x", "project")
        with self.assertRaises(ArtifactError):
            self.store.save("../bad", "ok.zip", b"x", "project")
        with self.assertRaises(ArtifactError):
            self.store.save(JOB, "ok.zip", b"", "project")
        with self.assertRaises(ArtifactError):
            self.store.save(JOB, "ok.png", b"x", "video")

    def test_corruption_detected(self):
        record = self.store.save(JOB, "ok.zip", b"original", "project")
        path = Path(self.tmp.name) / JOB / record["name"]
        path.write_bytes(b"tampered")
        with self.assertRaises(ArtifactError):
            self.store.read(JOB, record["name"])
        self.assertEqual(self.store.manifest(JOB), [])

    def test_symlink_rejected(self):
        record = self.store.save(JOB, "ok.zip", b"original", "project")
        target = Path(self.tmp.name) / JOB / record["name"]
        target.unlink()
        other = Path(self.tmp.name) / "other"
        other.write_bytes(b"outside")
        target.symlink_to(other)
        with self.assertRaises(ArtifactError):
            self.store.read(JOB, record["name"])


if __name__ == "__main__":
    unittest.main()
