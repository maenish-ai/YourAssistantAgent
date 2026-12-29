import tempfile
import unittest
import zipfile
from pathlib import Path

from project_artifacts import InvalidProject, build_project_zip, starter_project


class ProjectArtifactsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "project.zip"

    def test_real_starter_zip(self):
        evidence = starter_project("Example", self.path)
        self.assertEqual(evidence["files"], 3)
        self.assertEqual(evidence["bytes"], self.path.stat().st_size)
        with zipfile.ZipFile(self.path) as archive:
            self.assertIsNone(archive.testzip())
            self.assertIn("def greet", archive.read("main.py").decode())
            self.assertEqual(len(archive.namelist()), 3)

    def test_deterministic_export(self):
        first = starter_project("Example", self.path)["sha256"]
        second = starter_project("Example", self.path)["sha256"]
        self.assertEqual(first, second)

    def test_path_traversal_rejected(self):
        for path in ("../escape", "/root/file", "folder/../../bad", "a\\b", "a//b"):
            with self.subTest(path=path), self.assertRaises(InvalidProject):
                build_project_zip({path: "x"}, self.path)

    def test_invalid_name_and_content(self):
        with self.assertRaises(InvalidProject):
            starter_project("../bad", self.path)
        with self.assertRaises(InvalidProject):
            build_project_zip({"a.txt": object()}, self.path)

    def test_symlink_destination_rejected(self):
        target = Path(self.tmp.name) / "target"
        target.write_text("original")
        self.path.symlink_to(target)
        with self.assertRaises(InvalidProject):
            starter_project("Example", self.path)
        self.assertEqual(target.read_text(), "original")


if __name__ == "__main__":
    unittest.main()
