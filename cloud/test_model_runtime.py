from concurrent.futures import ThreadPoolExecutor
import hashlib
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import model_runtime
import scene_check


class ModelRuntime(unittest.TestCase):
    def test_private_copy_checked_and_removed(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "model"
            data = b"test" * 300000
            path.write_bytes(data)
            digest = hashlib.sha256(data).hexdigest()
            ort = Mock()
            snapshots = []

            def load(filename, options, providers):
                snapshot = Path(filename)
                self.assertNotEqual(snapshot, path)
                self.assertEqual(snapshot.read_bytes(), data)
                snapshots.append(snapshot)
                if len(snapshots) == 2:
                    raise RuntimeError("Load failed")

            ort.InferenceSession.side_effect = load
            with patch.dict(sys.modules, onnxruntime=ort):
                for size, sha in [(len(data), "0"*64), (len(data)-1, digest)]:
                    with self.assertRaises(ValueError):
                        model_runtime.load(path, size, sha)
                ort.InferenceSession.assert_not_called()
                model_runtime.load(path, len(data), digest)
                with self.assertRaises(RuntimeError):
                    model_runtime.load(path, len(data), digest)
                self.assertEqual(len(snapshots), 2)
                self.assertTrue(all(not snapshot.parent.exists() for snapshot in snapshots))

    def test_concurrent_load_is_shared(self):
        scene_check._session.cache_clear()
        self.addCleanup(scene_check._session.cache_clear)
        with patch.dict(os.environ, SCENE_MODEL="unused"), patch.object(model_runtime, "load") as load:
            with ThreadPoolExecutor(4) as pool:
                sessions = list(pool.map(lambda _: scene_check.session(), range(12)))
            self.assertTrue(all(item is load.return_value for item in sessions))
            load.assert_called_once()
