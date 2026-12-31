from pathlib import Path
import tempfile
import unittest

import owner_runtime


class ExclusiveWorker(unittest.TestCase):
    def test_one_worker_and_unlock(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with owner_runtime.exclusive(root):
                with self.assertRaises(SystemExit):
                    with owner_runtime.exclusive(root):
                        self.fail("Second worker acquired lock")
            with owner_runtime.exclusive(root):
                self.assertTrue((root / "worker.lock").is_file())

    def test_render_with_installed_tools(self):
        import os
        import shutil
        import ad_service
        import content_filter
        from artifact_store import ArtifactStore
        from test_image_artifacts import png
        if not (ad_service.FONT.is_file() and shutil.which("ffmpeg") and shutil.which("ffprobe")):
            if os.getenv("MAENISH_FONT"):
                self.fail("Missing FFmpeg, FFprobe or selected Arabic font")
            self.skipTest("Requires FFmpeg and Noto Arabic")
        with tempfile.TemporaryDirectory() as folder:
            database = str(Path(folder)/"sample.sqlite")
            store = ArtifactStore(database+".files")
            key = "a"*36
            records = [store.save(key,"sample.png",png(tag),"image") for tag in (1,90,210)]
            source = dict(artifacts=records, screened=content_filter.POLICY)
            result = ad_service.render(database,key,key,source,"منارة | شاهد البحر | احجز الآن")
            self.assertEqual(store.read(key,result["artifacts"][0]["name"])[4:8],b"ftyp")
