import tempfile
import unittest
from pathlib import Path

from image_artifacts import InvalidImageArtifacts, verify_images


def png(tag):
    # Signature, payload, and end marker: structural gate, not a full decoder.
    return b"\x89PNG\r\n\x1a\n" + bytes([tag]) * 40 + b"IEND\xaeB\x60\x82"


class ImageArtifactTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.paths = [Path(self.tmp.name) / f"{i}.png" for i in range(3)]
        for i, path in enumerate(self.paths):
            path.write_bytes(png(i + 1))

    def test_three_distinct_images(self):
        results = verify_images(self.paths)
        self.assertEqual(len(results), 3)
        self.assertEqual({r["format"] for r in results}, {"png"})
        self.assertEqual(len({r["sha256"] for r in results}), 3)

    def test_duplicate_rejected(self):
        self.paths[1].write_bytes(self.paths[0].read_bytes())
        with self.assertRaises(InvalidImageArtifacts):
            verify_images(self.paths)

    def test_missing_and_wrong_count_rejected(self):
        with self.assertRaises(InvalidImageArtifacts):
            verify_images(self.paths[:2])
        self.paths[0].unlink()
        with self.assertRaises(InvalidImageArtifacts):
            verify_images(self.paths)

    def test_invalid_content_rejected(self):
        self.paths[0].write_bytes(b"not an image" * 8)
        with self.assertRaises(InvalidImageArtifacts):
            verify_images(self.paths)


if __name__ == "__main__":
    unittest.main()
