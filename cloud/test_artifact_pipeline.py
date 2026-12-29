import tempfile
import unittest
import zipfile
from pathlib import Path

from artifact_pipeline import register_images, register_project
from artifact_store import ArtifactError, ArtifactStore
from project_artifacts import starter_project
from test_image_artifacts import png


JOB = "12345678-1234-1234-1234-123456789abc"


class ArtifactPipelineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.store = ArtifactStore(self.root / "stored")

    def test_real_zip_registered(self):
        path = self.root / "project.zip"
        starter_project("Sample", path)
        result = register_project(self.store, JOB, path)
        self.assertEqual(result["status"], "stored")
        saved = self.store.read(JOB, result["artifact"]["name"])
        with zipfile.ZipFile(path) as archive:
            self.assertEqual(len(archive.namelist()), 3)
        self.assertEqual(saved, path.read_bytes())

    def test_reject_unsafe_zip(self):
        path = self.root / "bad.zip"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("../escape.txt", "bad")
        with self.assertRaises(ArtifactError):
            register_project(self.store, JOB, path)

    def test_three_valid_png_files_registered(self):
        paths = []
        for index in range(3):
            path = self.root / f"image{index}.png"
            path.write_bytes(png(index + 1))
            paths.append(path)
        result = register_images(self.store, JOB, paths)
        self.assertFalse(result["generated_by_ai"])
        self.assertEqual(len(result["artifacts"]), 3)
        self.assertEqual(len(self.store.manifest(JOB)), 3)

    def test_reject_duplicate_png(self):
        paths = []
        for index in range(3):
            path = self.root / f"image{index}.png"
            path.write_bytes(png(1))
            paths.append(path)
        with self.assertRaises(ValueError):
            register_images(self.store, JOB, paths)
        self.assertEqual(self.store.manifest(JOB), [])


if __name__ == "__main__":
    unittest.main()
