import struct
import tempfile
import unittest
import zlib
from pathlib import Path

from image_artifacts import InvalidImageArtifacts, verify_images


def chunk(kind, payload):
    return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", zlib.crc32(kind + payload))


def png(tag):
    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 6, 0, 0, 0)
    pixels = b"\x00" + bytes([tag, 12, 34, 255])
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(pixels)) + chunk(b"IEND", b"")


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

    def test_corrupted_png_crc_rejected(self):
        damaged = bytearray(self.paths[0].read_bytes())
        damaged[29] ^= 1
        self.paths[0].write_bytes(damaged)
        with self.assertRaises(InvalidImageArtifacts):
            verify_images(self.paths)

    def test_truncated_png_rejected(self):
        self.paths[0].write_bytes(self.paths[0].read_bytes()[:-4])
        with self.assertRaises(InvalidImageArtifacts):
            verify_images(self.paths)


if __name__ == "__main__":
    unittest.main()
