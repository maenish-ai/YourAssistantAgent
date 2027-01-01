import hashlib
from pathlib import Path
from job_store import transaction
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import agent
import image_service
import on_demand
from test_image_artifacts import png


class OnDemandTests(unittest.TestCase):
    def setUp(self):
        probe = patch.object(image_service, "preflight", return_value=None)
        review = patch.object(image_service, "review_classic", return_value=None)
        self.review = review.start()
        self.addCleanup(review.stop)
        self.probe = probe.start()
        self.addCleanup(probe.stop)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        db = patch.object(agent, "DB", str(self.root / "job.sqlite"))
        db.start()
        self.addCleanup(db.stop)

    def test_cancel_never_opens_queue(self):
        with patch.object(agent, "process") as worker:
            self.assertEqual(on_demand.run("ثلاث صور عن البحر", lambda _: "لا"), 1)
            worker.assert_not_called()
            self.assertFalse(list(self.root.iterdir()))

    def test_wait_restart_never_runs_other_prompt(self):
        agent.init()
        with transaction(agent.DB) as db:
            db.execute("INSERT INTO jobs(id,prompt) VALUES('old','private')")
            db.execute("INSERT INTO images VALUES('old','queued',NULL)")
        with patch.object(image_service.content_filter, "session"), patch.object(
                image_service.content_filter, "check", side_effect=lambda data: hashlib.sha256(data).digest()*96), patch.object(
                image_service, "fetch", side_effect=[png(i) for i in range(3)]) as fetch, patch.object(
                image_service, "decode", side_effect=lambda data: data), patch.object(
                image_service.time, "time", return_value=1000) as clock, patch.object(
                on_demand.time, "sleep", side_effect=KeyboardInterrupt) as sleep:
            with self.assertRaises(KeyboardInterrupt):
                on_demand.run("صور عن أشجار", lambda _: "نعم")
            sleep.side_effect = lambda seconds: setattr(clock, "return_value", clock.return_value + seconds)
            self.assertEqual(on_demand.run("صور عن أشجار", lambda _: "نعم"), 0)
            self.assertEqual([call.args[0] for call in fetch.call_args_list], ["أشجار"]*3)
            self.assertEqual(clock.return_value, 1092)
        path, = self.root.glob("*/images.zip")
        self.assertEqual(path.stat().st_mode & 0o077, 0)
        with zipfile.ZipFile(path) as archive:
            self.assertEqual([archive.read(n) for n in archive.namelist()], [png(i) for i in range(3)])

    def test_invalid_digest_never_published(self):
        key = "a"*36
        with self.assertRaises(ValueError):
            on_demand.export(key, dict(archive_sha256="bad", artifacts=[]))
        self.assertFalse((self.root / key / "images.zip").exists())

    def test_campaign_delivers_both_files(self):
        agent.init()
        key = "b"*36
        store = agent.ArtifactStore(agent.DB + ".files")
        parts = [store.save(key, "image.png", png(i), "image") for i in range(3)]
        with transaction(agent.DB) as db:
            db.executemany("INSERT INTO image_parts VALUES(?,?,?)",
                           [(key, i, part["name"]) for i, part in enumerate(parts)])
        source = image_service.bundle(store, key, parts)
        video = store.save(key, "ad.mp4", b"test video", "video")
        path = on_demand.export(key, dict(video_sha256=video["sha256"], artifacts=[video],
                                          source_sha256=hashlib.sha256(source).hexdigest()))
        self.assertEqual(path.read_bytes(), b"test video")
        self.assertEqual(path.with_name("images.zip").read_bytes(), source)

    def test_partial_combined_delivery(self):
        text = "صور إعلانية وفيديو لمقهى | بن الصباح | قهوة طازجة | زرنا اليوم"
        store = agent.ArtifactStore(agent.DB + ".files")
        originals = [png(i) for i in range(3)]
        designs = [png(i) for i in range(3,6)]
        for index,(posters_ok, video_ok) in enumerate(((False,True),(True,False),(False,False),(True,True))):
            with self.subTest(posters=posters_ok,video=video_ok):
                def render(database,key,parent,source,lines):
                    if not video_ok:
                        raise OSError("video encoder")
                    self.assertEqual([store.read(key,r["name"]) for r in source["artifacts"]],originals)
                    clip = store.save(key,"ad.mp4",b"test video","video")
                    return dict(artifacts=[clip], video_sha256=clip["sha256"])

                with patch.object(image_service.content_filter,"session"), \
                        patch.object(image_service.content_filter,"check",side_effect=lambda b: hashlib.sha256(b).digest()*96), \
                        patch.object(agent.scene_check,"session"),patch.object(agent.scene_check,"check"), \
                        patch.object(image_service,"fetch",side_effect=originals) as fetch, \
                        patch.object(image_service,"decode",side_effect=lambda b:b), \
                        patch.object(image_service.time,"time",return_value=1000+index*200) as clock, \
                        patch.object(on_demand.time,"sleep",side_effect=lambda n:setattr(clock,"return_value",clock.return_value+n)), \
                        patch.object(agent.posters,"compose",side_effect=designs if posters_ok else [designs[0],ValueError("clipped")]), \
                        patch.object(agent.ad_service,"render",side_effect=render) as encoder:
                    self.assertEqual(on_demand.run(text,lambda _: "نعم"),0 if posters_ok and video_ok else 2)
                    self.assertEqual(fetch.call_count,3)
                    encoder.assert_called_once()
                with transaction(agent.DB) as db:
                    key,result=db.execute("SELECT id,result FROM jobs ORDER BY rowid DESC LIMIT 1").fetchone()
                folder=self.root/key
                with zipfile.ZipFile(folder/"images.zip") as archive:
                    self.assertEqual([archive.read(n) for n in archive.namelist()], designs if posters_ok else originals)
                self.assertEqual((folder/"ad.mp4").exists(),video_ok)
                if not posters_ok:
                    self.assertIn("الأصلية",result)
                if not video_ok:
                    self.assertIn("تعذر",result)

    def test_calculator_is_local(self):
        try:
            import wasmtime
        except ImportError:
            self.skipTest("Wasmtime not installed")
        with patch.object(image_service, "fetch") as fetch:
            code = on_demand.run("اعملي حاسبة الربح تساوي سعر البيع ناقص سعر الشراء",
                                 lambda _: self.fail("Unexpected provider consent"))
            self.assertEqual(code, 0)
            fetch.assert_not_called()
        path, = self.root.glob("*/project.zip")
        with zipfile.ZipFile(path) as archive:
            self.assertIn("calculator.wasm", archive.namelist())
            self.assertIsNone(archive.testzip())

    def test_interrupted_request_not_resent(self):
        agent.init()
        with transaction(agent.DB) as db:
            db.execute("INSERT INTO jobs(id,prompt) VALUES('old','أشجار')")
            db.execute("INSERT INTO images VALUES('old','running',NULL)")
        with patch.object(image_service, "fetch") as fetch:
            self.assertEqual(on_demand.run("صور عن أشجار", lambda _: "نعم"), 1)
            fetch.assert_not_called()

    def test_offline_ad_never_submits_or_takes_over_pending_request(self):
        text = "فيديو إعلاني لمقهى | قهوة الصباح | اطلب الآن"
        action, spec = agent.planner.propose(text)
        self.assertEqual(action, "campaign")
        self.assertNotIn("قهوة الصباح",spec.splitlines()[0])
        self.assertEqual(spec.splitlines()[1],"مقهى | قهوة الصباح | اطلب الآن")
        self.assertEqual(agent.planner.propose(text+" | إضافي")[0],"campaign")
        self.assertEqual(agent.planner.propose(text+" | إضافي | زائد")[0],"clarify")
        agent.init()
        with transaction(agent.DB) as db:
            db.execute("INSERT INTO jobs(id,prompt) VALUES('other',?)",(spec,))
            db.execute("INSERT INTO images VALUES('other','queued',NULL)")
        with patch.object(image_service,"generate") as generate:
            self.assertEqual(on_demand.run(text,offline=True),1)
            self.assertEqual(on_demand.run("صور عن البحر",offline=True),1)
            generate.assert_not_called()
        with transaction(agent.DB) as db:
            self.assertEqual(db.execute("SELECT state FROM images WHERE id='other'").fetchone(),("queued",))
