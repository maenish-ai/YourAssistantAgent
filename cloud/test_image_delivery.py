import hashlib, io, zipfile, urllib.error
import http.client
import json
from job_store import transaction
import tempfile
import threading
import unittest
from unittest.mock import patch
from pathlib import Path

import agent
import image_service
from artifact_store import ArtifactStore, ArtifactError
from test_image_artifacts import png


class ImageDelivery(unittest.TestCase):
    job = "abcdefab-1234-1234-1234-123456789abc"

    def setUp(self):
        probe = patch.object(image_service, "preflight", return_value=None)
        review = patch.object(image_service, "review_classic", return_value=None)
        self.review = review.start()
        self.addCleanup(review.stop)
        self.probe = probe.start()
        self.addCleanup(probe.stop)
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        config = patch.multiple(agent, DB=temporary.name+"/jobs.sqlite", TOKEN="owner")
        config.start()
        self.addCleanup(config.stop)
        for name in ("session","check"):
            gate = patch.object(agent.content_filter,name)
            gate.start()
            self.addCleanup(gate.stop)
        agent.content_filter.check.side_effect = lambda data: hashlib.sha256(data).digest()*96
        agent.init()
        server = agent.ThreadingHTTPServer(("127.0.0.1", 0),agent.Handler)
        self.port = server.server_port
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

    def call(self, path, body=None, owner=True, consent=False, plan=False):
        headers = {"Authorization":"Bearer owner" if owner else "Bearer wrong"}
        if plan:
            headers["X-Plan"]="arabic-v1"
        if consent:
            headers["X-Public-Consent"] = image_service.CONSENT
        conn = http.client.HTTPConnection("127.0.0.1",self.port,timeout=5)
        conn.request("GET" if body is None else "PUT",path,body,headers)
        response = conn.getresponse()
        data = response.read()
        conn.close()
        return response.status, data

    def test_authenticated_delivery(self):
        request = "/images/"+self.job
        self.assertEqual(self.call(request,b"boat")[0],403)
        self.assertEqual(self.call(request,b"boat",False,True)[0],401)
        self.assertEqual(self.call(request,b"boat",consent=True)[0],202)
        self.assertEqual(self.call("/jobs/"+self.job,b"boat")[0],409)
        with patch.object(image_service,"fetch",return_value=b"test") as fetch, \
                patch.object(image_service,"decode",side_effect=[png(1),png(2),png(3)]), \
                patch.object(image_service.time,"time",return_value=1000) as clock:
            self.assertTrue(agent.process())
            self.assertFalse(agent.process())
            self.assertEqual(json.loads(self.call("/jobs/latest")[1])["image_progress"],
                             dict(completed=1,total=3,retry_after=46))
            self.assertEqual(self.call("/artifacts/"+self.job+"/images.zip")[0],404)
            agent.init()
            other="/jobs/"+"a"*36
            self.assertEqual(self.call(other,"قائمة ماء".encode())[0],202)
            self.assertTrue(agent.process())
            self.assertEqual(self.call(other)[0],200)
            for second in (1046,1092):
                clock.return_value=second
                self.assertTrue(agent.process())
            self.assertEqual(fetch.call_count,3)
            self.assertEqual(self.call(request,b"boat",consent=True)[0],200)
            self.assertFalse(agent.process())
        records = json.loads(self.call("/jobs/"+self.job)[1])["delivery"]["artifacts"]
        self.assertEqual(len(records),3)
        url = "/artifacts/"+self.job+"/images.zip"
        self.assertEqual(self.call(url,owner=False)[0],401)
        status,data = self.call(url)
        self.assertEqual(status,200)
        self.assertEqual(hashlib.sha256(data).hexdigest(),json.loads(self.call("/jobs/"+self.job)[1])["delivery"]["archive_sha256"])
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            self.assertEqual([archive.read(n) for n in archive.namelist()],[png(i) for i in (1,2,3)])
        for i,record in enumerate(records):
            path = "/artifacts/"+self.job+"/"+record["name"]
            self.assertEqual(self.call(path,owner=False)[0],401)
            self.assertEqual(self.call(path.replace(self.job,"a"*36))[0],404)
            self.assertEqual(self.call(path),(200,png(i+1)))
            (Path(agent.DB+".files")/self.job/record["name"]).write_bytes(b"changed")
            self.assertEqual(self.call(path)[0],404)

        self.assertEqual(self.call(url)[0],404)

    def test_transient_then_payment_stops(self):
        self.call("/images/"+self.job,b"boat",consent=True)
        errors = [urllib.error.HTTPError("",code,"",headers,None)
                  for code,headers in [(503,{"Retry-After":"60"}),(402,{})]]
        with patch.object(image_service,"fetch",side_effect=errors) as fetch, patch.object(image_service.time,"time",return_value=1000) as clock:
            agent.process()
            clock.return_value=1059
            self.assertFalse(agent.process())
            clock.return_value=1060
            self.assertTrue(agent.process())
            self.assertIn("الدفع",json.loads(self.call("/jobs/latest")[1])["result"])
            self.assertEqual(fetch.call_count,2)
        self.assertEqual(json.loads(self.call("/jobs/latest")[1])["image_state"],"failed")

    def test_interrupted_no_resubmit(self):
        self.call("/images/"+self.job,b"boat",consent=True)
        with transaction(agent.DB) as db:
            db.execute("UPDATE images SET state='running'")
        agent.init()
        with patch.object(image_service,"generate") as generate:
            agent.process()
            generate.assert_not_called()
        self.assertEqual(json.loads(self.call("/jobs/latest")[1])["image_state"],"failed")

    def test_reject_job_directory_link(self):
        store = ArtifactStore(agent.DB+".files")
        (store.root/self.job).symlink_to(store.root,target_is_directory=True)
        with self.assertRaises(ArtifactError):
            store.save(self.job,"test.png",png(1),"image")

    def test_ad_requires_ready_images_and_validates_download(self):
        ad = "12345678-1234-1234-1234-123456789abc"
        route = "/ads/"+ad+"/"+self.job
        title = "شراع | رحلة بحرية | احجز الآن".encode()
        self.assertEqual(self.call(route,title,False)[0],401)
        self.assertEqual(self.call(route,title)[0],409)
        with transaction(agent.DB) as db:
            db.execute("INSERT INTO jobs(id,prompt,result) VALUES(?,?,?)",(self.job,"boat","ready"))
            db.execute("INSERT INTO images VALUES(?, 'ready', '{}')",(self.job,))
        self.assertEqual(self.call(route,b"invalid")[0],400)
        self.assertEqual(self.call(route,title)[0],202)
        self.assertEqual(self.call("/follow/"+ad+"/"+self.job,title)[0],409)
        url="/artifacts/"+ad+"/ad.mp4"
        self.assertEqual(self.call(url)[0],404)
        store=ArtifactStore(agent.DB+".files")
        record=store.save(ad,"ad.mp4",b"sample"*20,"video")
        with patch.object(agent.ad_service,"render",return_value=dict(screened=agent.content_filter.POLICY,video_sha256=record["sha256"],artifacts=[record])) as render:
            self.assertTrue(agent.process())
            self.assertEqual(self.call(route,title)[0],200)
            self.assertFalse(agent.process())
            render.assert_called_once()
        self.assertEqual(self.call(url,owner=False)[0],401)
        self.assertEqual(self.call(url),(200,b"sample"*20))
        self.assertEqual(self.call("/artifacts/"+ad+"/images.zip")[0],404)
        (store.root/ad/record["name"]).write_bytes(b"bad")
        self.assertEqual(self.call(url)[0],404)

    def test_local_ffmpeg(self):
        import shutil
        if not (agent.ad_service.FONT.exists() and shutil.which("ffmpeg") and shutil.which("ffprobe")):
            self.skipTest("Requires the ad server's FFmpeg and Noto Arabic")
        store = ArtifactStore(agent.DB+".files")
        source = {"artifacts":[store.save(self.job,"test.png",png(i),"image") for i in (1,90,210)]}
        key = "12345678-1234-1234-1234-123456789abc"
        video = agent.ad_service.render(agent.DB,key,self.job,source,"شراع | رحلة بحرية | احجز الآن")
        data = store.read(key,video["video_sha256"]+".mp4")
        self.assertEqual(data[4:8],b"ftyp")

    def test_project_delivery(self):
        import importlib.util
        if not importlib.util.find_spec("wasmtime"):
            self.skipTest("Install requirements-calculator.txt")
        import wasmtime
        route = "/projects/"+self.job
        download = "/artifacts/"+self.job+"/project.zip"
        spec = "حاسبة الخصم | السعر | النسبة | x*(1-y/100)".encode()
        self.assertEqual(self.call(route,spec,False)[0],401)
        self.assertEqual(self.call(route,spec)[0],202)
        self.assertEqual(self.call("/jobs/"+self.job,spec)[0],409)
        self.assertEqual(self.call("/images/"+self.job,spec,consent=True)[0],409)
        self.assertEqual(self.call(download)[0],404)
        self.assertTrue(agent.process())
        self.assertEqual(self.call(route,spec)[0],200)
        self.assertFalse(agent.process())
        delivery = json.loads(self.call("/jobs/latest")[1])["delivery"]
        self.assertEqual(self.call(download,owner=False)[0],401)
        self.assertEqual(self.call(download.replace("project","images"))[0],404)
        code,data = self.call(download)
        self.assertEqual(code,200)
        self.assertEqual(hashlib.sha256(data).hexdigest(),delivery["project_sha256"])
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            store = wasmtime.Store()
            module = wasmtime.Module(store.engine,archive.read("calculator.wasm"))
            self.assertFalse(module.imports)
            calc = wasmtime.Instance(store,module,[]).exports(store)["calculate"]
            self.assertEqual(calc(store,120.,25.),90.)
        (Path(agent.DB+".files")/self.job/delivery["artifacts"][0]["name"]).write_bytes(b"changed")
        self.assertEqual(self.call(download)[0],404)

    def test_bad_project(self):
        spec = "اختبار | سعر | عدد | x**y".encode()
        self.assertEqual(self.call("/projects/"+self.job,spec)[0],202)
        self.assertTrue(agent.process())
        result = json.loads(self.call("/jobs/latest")[1])
        self.assertEqual(result["project_state"],"failed")
        self.assertNotIn("delivery",result)

    def test_recent_attachments(self):
        import importlib.util
        if not importlib.util.find_spec("imageio_ffmpeg"):
            self.skipTest("CI media generator unavailable")
        import ci_relay
        store=ArtifactStore(agent.DB+".files")
        with transaction(agent.DB) as db:
            ci_relay.add_media(db,store)
            key=db.execute("SELECT id FROM jobs ORDER BY rowid DESC LIMIT 1").fetchone()[0]
            history=agent.recent_history(db,key)
        self.assertEqual(len(history),2)
        self.assertEqual(set(history[0]["delivery"]),{"archive_sha256"})
        self.assertEqual(set(history[1]["delivery"]),{"video_sha256","source_sha256"})
        self.assertNotEqual(history[0]["delivery"]["archive_sha256"],history[1]["delivery"]["source_sha256"])
        for turn,field,name in [(history[0],"archive_sha256","images.zip"),
                                (history[1],"video_sha256","ad.mp4"),
                                (history[1],"source_sha256","images.zip")]:
            path="/artifacts/"+turn["id"]+"/"+name
            self.assertEqual(self.call(path,owner=False)[0],401)
            status,data=self.call(path)
            self.assertEqual(status,200)
            self.assertEqual(turn["delivery"][field],hashlib.sha256(data).hexdigest())
        self.assertEqual(self.call("/artifacts/"+history[0]["id"]+"/ad.mp4")[0],404)

    def test_quota_limits_survive_restart(self):
        from email.utils import formatdate
        url="/images/"+self.job
        self.call(url,b"boat",consent=True)
        error=urllib.error.HTTPError("",429,"secret",{"Retry-After":formatdate(1360,usegmt=True)},None)
        with patch.object(image_service.time,"time",return_value=1000) as clock, patch.object(image_service,"fetch",side_effect=error) as fetch:
            self.assertTrue(agent.process())
            reply=json.loads(self.call("/jobs/latest")[1])
            self.assertIn("حدّ الطلبات",reply["result"])
            self.assertNotIn("secret",reply["result"])
            self.assertEqual(self.call(url,b"boat",consent=True)[0],200)
            agent.init()
            self.call("/images/"+"b"*36,b"other",consent=True)
            clock.return_value=1359
            self.assertFalse(agent.process())
            self.assertEqual(json.loads(self.call("/jobs/latest")[1])["image_progress"]["retry_after"],1)
            fetch.assert_called_once()

    def test_temporary_error_limit(self):
        self.call("/images/"+self.job,b"boat",consent=True)
        errors=[urllib.error.HTTPError("",503,"",{},None) for _ in range(3)]
        with patch.object(image_service.time,"time") as clock, patch.object(image_service,"fetch",side_effect=errors) as fetch:
            for t in [1000,1046,1092]:
                clock.return_value=t
                self.assertTrue(agent.process())
            self.assertEqual(fetch.call_count,3)
            self.assertFalse(agent.process())
        self.assertIn("503",json.loads(self.call("/jobs/latest")[1])["result"])

    def test_duplicate_stops_early(self):
        self.call("/images/"+self.job,b"boat",consent=True)
        with patch.object(image_service.time,"time",return_value=1000) as clock, patch.object(image_service,"fetch",return_value=b"x"), patch.object(image_service,"decode",return_value=png(1)):
            self.assertTrue(agent.process())
            clock.return_value=1046
            self.assertTrue(agent.process())
            self.assertFalse(agent.process())
        self.assertIn("مكررة",json.loads(self.call("/jobs/latest")[1])["result"])
        self.assertEqual(self.call("/artifacts/"+self.job+"/images.zip")[0],404)

    def test_campaign_requires_review_and_separates_captions(self):
        route="/jobs/"+self.job
        text="اعملي فيديو إعلاني لرحلات بحرية".encode()
        code,data=self.call(route,text,plan=True)
        proposal=json.loads(data)
        self.assertEqual((code,proposal["action"]),(200,"campaign"))
        self.assertFalse(agent.process())
        self.assertEqual(self.call(route)[0],404)
        path="/campaigns/"+self.job
        spec=proposal["result"].encode()
        self.assertEqual(self.call(path,spec)[0],403)
        self.assertEqual(self.call(path,b"missing",consent=True)[0],400)
        self.assertEqual(self.call(path,spec,consent=True)[0],202)
        visual,lines=proposal["result"].split("\n")
        with patch.object(image_service,"generate",return_value=({"archive_sha256":"a"*64},"ready")) as gen, patch.object(agent.ad_service,"render",return_value={"video_sha256":"b"*64}) as render:
            self.assertTrue(agent.process())
            gen.assert_called_once_with(agent.DB,self.job,visual,campaign=True)
            self.assertEqual(render.call_args.args[-1],lines)
            self.assertFalse(agent.process())
        self.assertEqual(json.loads(self.call(route)[1])["delivery"]["video_sha256"],"b"*64)

    def test_campaign_brand_stays_local(self):
        copy = "رحلات الساحل | غروب على البحر | احجز اليوم"
        request = "اعملي فيديو إعلاني عربي ٣٠ ثانية لرحلة إلى المنارة | "
        action, spec = agent.planner.propose(request + copy)
        self.assertEqual(action, "campaign")
        visual = agent.scene_check.TEMPLATES["رحلة إلى المنارة"][1]
        self.assertEqual(spec, visual + "\n" + copy)
        for bad in (copy + " | زائد", "مقهى | قهوة | زرنا", " | وصف | زرنا"):
            self.assertEqual(agent.planner.propose(request + bad)[0], "clarify")
        path = "/campaigns/" + self.job
        self.assertEqual(self.call(path, ("private\n" + copy).encode(), consent=True)[0], 400)
        self.assertEqual(self.call(path, spec.encode())[0], 403)
        self.assertEqual(self.call(path, spec.encode(), consent=True)[0], 202)
        with patch.object(image_service, "generate", return_value=({"archive_sha256":"a"*64}, "ready")) as gen, \
                patch.object(agent.ad_service, "render", return_value={"video_sha256":"b"*64}) as render:
            self.assertTrue(agent.process())
            gen.assert_called_once_with(agent.DB, self.job, visual, campaign=True)
            self.assertEqual(render.call_args.args[-1], copy)

    def test_arabic_review_no_execution(self):
        for text,action in [("بدي حاسبة خصم","calculator"),("حاسبة الرواتب","clarify"),
                            ("اعملي ٣ صور مختلفة عن البحر","images"),("صور ليل","images"),
                            ("فيديو إعلاني","clarify")]:
            code,data=self.call("/jobs/"+self.job,text.encode(),plan=True)
            self.assertEqual((code,json.loads(data)["action"]),(200,action))
        self.assertFalse(agent.process())
        self.assertIsNone(agent.planner.propose("كيف أصمم فيديو إعلاني؟"))
        self.assertEqual(self.call("/jobs/"+self.job,"بدي حاسبة خصم".encode())[0],202)

    def test_campaign_video_failure_preserves_images(self):
        self.call("/campaigns/"+self.job,agent.planner.propose("فيديو إعلاني لرحلات بحرية")[1].encode(),consent=True)
        with patch.object(image_service,"generate",return_value=({"archive_sha256":"a"*64},"ready")), patch.object(agent.ad_service,"render",side_effect=OSError):
            agent.process()
        result=json.loads(self.call("/jobs/latest")[1])
        self.assertIn("تعذّر",result["result"])
        self.assertIn("archive_sha256",result["delivery"])
        self.assertNotIn("video_sha256",result["delivery"])

    def test_missing_filter_prevents_external_request(self):
        self.call("/images/"+self.job,b"boat",consent=True)
        agent.content_filter.session.side_effect=agent.content_filter.Unavailable()
        with patch.object(image_service,"fetch") as fetch:
            self.assertTrue(agent.process())
            fetch.assert_not_called()
        reply=json.loads(self.call("/jobs/latest")[1])
        self.assertIn("CONTENT_MODEL",reply["result"])
        self.assertNotIn("delivery",reply)

    def test_rejection_prevents_storage_and_rendering(self):
        self.call("/campaigns/"+self.job,agent.planner.propose("فيديو إعلاني لرحلات بحرية")[1].encode(),consent=True)
        session=patch.object(agent.scene_check,"session")
        session.start()
        self.addCleanup(session.stop)
        agent.content_filter.check.side_effect=agent.content_filter.Rejected()
        with patch.object(image_service,"fetch",return_value=b"x"), patch.object(image_service,"decode",return_value=png(1)), patch.object(agent.ad_service,"render") as render:
            self.assertTrue(agent.process())
            render.assert_not_called()
        self.assertFalse(list(Path(agent.DB+".files").rglob("*.png")))
        self.assertIn("حُجبت",json.loads(self.call("/jobs/latest")[1])["result"])
        self.assertEqual(self.call("/artifacts/"+self.job+"/ad.mp4")[0],404)

    def test_legacy_video_cannot_skip_screening(self):
        store=ArtifactStore(agent.DB+".files")
        item=store.save(self.job,"ad.mp4",b"old","video")
        with transaction(agent.DB) as db:
            db.execute("INSERT INTO images VALUES(?, 'ready', ?)",(self.job,json.dumps(dict(video_sha256=item["sha256"],artifacts=[item]))))
        self.assertEqual(self.call("/artifacts/"+self.job+"/ad.mp4")[0],403)

    def test_unrecognized_subject_needs_clarification(self):
        self.assertEqual(agent.planner.propose("فيديو إعلاني لمكتبة")[0],"clarify")
        spec=agent.planner.propose("فيديو إعلاني لرحلات بحرية")[1]
        invalid=spec.replace("رحلات بحرية","مقهى")
        self.assertEqual(self.call("/campaigns/"+self.job,invalid.encode(),consent=True)[0],400)
        self.assertFalse(agent.process())

    def test_reviewed_duplicate_replaced_once_across_restart_and_quota(self):
        visual=agent.planner.propose("صور عن البحر")[1]
        self.call("/images/"+self.job,visual.encode(),consent=True)
        throttle=urllib.error.HTTPError("",429,"",{"Retry-After":"70"},None)
        with patch.object(agent.scene_check,"session"),patch.object(agent.scene_check,"check"), \
                patch.object(image_service.time,"time",return_value=1000) as clock, \
                patch.object(image_service,"fetch",side_effect=[b"a",b"a",throttle,b"b",b"c"]) as fetch, \
                patch.object(image_service,"decode",side_effect=[png(1),png(1),png(2),png(3)]):
            for clock.return_value in (1000,1046):
                self.assertTrue(agent.process())
            self.assertIn("صورة بديلة",json.loads(self.call("/jobs/latest")[1])["progress_text"])
            self.assertEqual(self.call("/artifacts/"+self.job+"/images.zip")[0],404)
            agent.init()
            clock.return_value=1091
            self.assertFalse(agent.process())
            clock.return_value=1092
            self.assertTrue(agent.process())
            agent.init()
            clock.return_value=1161
            self.assertFalse(agent.process())
            for clock.return_value in (1162,1208):
                self.assertTrue(agent.process())
            self.assertEqual([call.args[0] for call in fetch.call_args_list],[visual]*5)
            seeds=[call.args[1] for call in fetch.call_args_list]
            self.assertNotEqual(seeds[1],seeds[2])
            self.assertEqual(seeds[2],seeds[3])
            code,data=self.call("/artifacts/"+self.job+"/images.zip")
            self.assertEqual(code,200)
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                self.assertEqual([archive.read(n) for n in archive.namelist()],[png(1),png(2),png(3)])

    def test_reviewed_unsafe_never_replaced(self):
        visual=agent.planner.propose("صور عن البحر")[1]
        self.call("/images/"+self.job,visual.encode(),consent=True)
        agent.content_filter.check.side_effect=agent.content_filter.Rejected()
        with patch.object(agent.scene_check,"session"), \
                patch.object(image_service.time,"time",return_value=1000) as clock, \
                patch.object(image_service,"fetch",return_value=b"x") as fetch, \
                patch.object(image_service,"decode",return_value=png(1)):
            self.assertTrue(agent.process())
            clock.return_value=1100
            self.assertFalse(agent.process())
            fetch.assert_called_once()
            self.assertFalse(list(Path(agent.DB+".files").rglob("*.png")))

    def test_scene_failure_stops_campaign(self):
        spec=agent.planner.propose("فيديو إعلاني لرحلة إلى المنارة")[1]
        self.assertEqual(self.call("/campaigns/"+self.job,spec.encode(),consent=True)[0],202)
        with patch.object(agent.scene_check,"session"), patch.object(agent.scene_check,"check",side_effect=agent.scene_check.Mismatch()) as check, patch.object(image_service,"fetch",return_value=b"x"), patch.object(image_service,"decode",return_value=png(1)), patch.object(agent.ad_service,"render") as render:
            with patch.object(image_service.time,"time",return_value=1000) as clock:
                self.assertTrue(agent.process())
                check.assert_called_once_with(png(1),"lighthouse")
                clock.return_value=1046
                self.assertTrue(agent.process())
                clock.return_value=1092
                self.assertFalse(agent.process())
                self.assertEqual(check.call_count,2)
            render.assert_not_called()
        self.assertFalse(list(Path(agent.DB+".files").rglob("*.png")))
        reply=json.loads(self.call("/jobs/latest")[1])
        self.assertIn("لم تطابق",reply["result"])
        self.assertNotIn("delivery",reply)

    def test_absent_scene_model_no_request(self):
        spec=agent.planner.propose("فيديو إعلاني لمقهى")[1]
        self.call("/campaigns/"+self.job,spec.encode(),consent=True)
        with patch.object(agent.scene_check,"session",side_effect=agent.scene_check.Unavailable()), patch.object(image_service,"fetch") as fetch:
            self.assertTrue(agent.process())
            fetch.assert_not_called()
        self.assertIn("SCENE_MODEL",json.loads(self.call("/jobs/latest")[1])["result"])

    def test_scene_margin_and_invalid_scores(self):
        scores=[0.0]*len(agent.scene_check.TOKENS)
        scores[0]=29
        self.assertTrue(agent.scene_check.matches("boat",scores))
        self.assertFalse(agent.scene_check.matches("coffee",scores))
        scores[1]=27
        self.assertFalse(agent.scene_check.matches("boat",scores))
        scores[1]=float("nan")
        self.assertFalse(agent.scene_check.matches("boat",scores))
        self.assertFalse(agent.scene_check.matches("boat",[30]))

    def test_combined_campaign_private_copy_and_two_downloads(self):
        text="اعملي ٣ صور إعلانية وفيديو لرحلة شاطئية | رحلات الموج | أمسية على البحر | احجز مقعدك"
        plan=json.loads(self.call("/jobs/"+self.job,text.encode(),plan=True)[1])
        self.assertEqual(plan["action"],"campaign")
        visual,copy=plan["result"].splitlines()
        self.assertEqual(visual,agent.scene_check.TEMPLATES["رحلة شاطئية"][1])
        self.assertTrue(copy.startswith(agent.planner.COMBINED))
        self.assertEqual(agent.planner.propose(text.split("|")[0])[0],"clarify")
        route="/campaigns/"+self.job
        spec=plan["result"].encode()
        self.assertEqual(self.call(route,spec)[0],403)
        self.assertEqual(self.call(route,spec+b" | bad",consent=True)[0],400)
        self.assertEqual(self.call(route,spec,consent=True)[0],202)
        store=ArtifactStore(agent.DB+".files")
        clip=store.save(self.job,"ad.mp4",b"test clip","video")
        video=dict(provider="FFmpeg",screened=agent.content_filter.POLICY,video_sha256=clip["sha256"],artifacts=[clip])
        with patch.object(agent.scene_check,"session"),patch.object(agent.scene_check,"check"), \
                patch.object(image_service,"fetch",return_value=b"x") as fetch, \
                patch.object(image_service,"decode",side_effect=[png(1),png(2),png(3)]), \
                patch.object(image_service.time,"time",return_value=1000) as clock, \
                patch.object(agent.posters,"compose",side_effect=[png(4),png(5),png(6)]) as compose, \
                patch.object(agent.ad_service,"render",return_value=video) as render:
            for clock.return_value in (1000,1046,1092):
                self.assertTrue(agent.process())
            self.assertEqual([c.args[0] for c in fetch.call_args_list],[visual]*3)
            self.assertEqual(render.call_args.args[-1],copy.removeprefix(agent.planner.COMBINED))
            self.assertEqual([c.args[0] for c in compose.call_args_list],[png(1),png(2),png(3)])
        agent.init()
        base="/artifacts/"+self.job+"/"
        for name in ("images.zip","ad.mp4"):
            self.assertEqual(self.call(base+name,owner=False)[0],401)
        self.assertEqual(self.call(base+"ad.mp4"),(200,b"test clip"))
        code,data=self.call(base+"images.zip")
        self.assertEqual(code,200)
        self.assertEqual(hashlib.sha256(data).hexdigest(),video["source_sha256"])
        self.assertNotEqual(video["source_sha256"],video["original_sha256"])
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            self.assertEqual([archive.read(n) for n in archive.namelist()],[png(4),png(5),png(6)])
        import receive_once
        _,files=receive_once.snapshot(Path(agent.DB).parent,self.job,recover=True)
        self.assertEqual(files[base+"images.zip"],data)
        self.assertEqual(files[base+"ad.mp4"],b"test clip")

    def test_campaign_zip_after_restart(self):
        self.call("/campaigns/"+self.job,agent.planner.propose("فيديو إعلاني لمقهى")[1].encode(),consent=True)
        with patch.object(agent.scene_check,"session"), patch.object(agent.scene_check,"check"), \
                patch.object(image_service,"fetch",return_value=b"test"), \
                patch.object(image_service,"decode",side_effect=[png(1),png(2),png(3)]), \
                patch.object(image_service.time,"time",return_value=1000) as clock, \
                patch.object(agent.ad_service,"render",return_value=dict(screened=agent.content_filter.POLICY,video_sha256="b"*64)):
            for second in (1000,1046,1092):
                clock.return_value=second
                self.assertTrue(agent.process())
        agent.init()
        path="/artifacts/"+self.job+"/images.zip"
        self.assertEqual(self.call(path,owner=False)[0],401)
        status,data=self.call(path)
        self.assertEqual(status,200)
        digest=json.loads(self.call("/jobs/latest")[1])["delivery"]["source_sha256"]
        self.assertEqual(hashlib.sha256(data).hexdigest(),digest)
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            self.assertEqual([archive.read(n) for n in archive.namelist()],[png(1),png(2),png(3)])
        with transaction(agent.DB) as db:
            db.execute("DELETE FROM image_parts WHERE id=? AND idx=1",(self.job,))
        self.assertEqual(self.call(path)[0],404)

    def test_one_quota_pause_preserves_progress_after_restart(self):
        self.call("/images/"+self.job,b"boat",consent=True)
        throttle=urllib.error.HTTPError("",429,"",{"Retry-After":"80"},None)
        with patch.object(image_service.time,"time",return_value=1000) as clock, \
                patch.object(image_service,"fetch",side_effect=[b"a",throttle,b"b",b"c"]) as fetch, \
                patch.object(image_service,"decode",side_effect=[png(1),png(2),png(3)]):
            self.assertTrue(agent.process())
            clock.return_value=1046
            self.assertTrue(agent.process())
            agent.init()
            reply=json.loads(self.call("/jobs/latest")[1])
            self.assertIn("حدّ الطلبات",reply["progress_text"])
            self.assertEqual(reply["image_progress"],dict(completed=1,total=3,retry_after=80))
            clock.return_value=1125
            self.assertFalse(agent.process())
            for clock.return_value in (1126,1172):
                self.assertTrue(agent.process())
            self.assertEqual(fetch.call_count,4)
            self.assertEqual(fetch.call_args_list[1],fetch.call_args_list[2])
            self.assertEqual(self.call("/artifacts/"+self.job+"/images.zip")[0],200)

    def test_repeat_quota_stops_across_slots(self):
        self.call("/images/"+self.job,b"boat",consent=True)
        def throttle():
            return urllib.error.HTTPError("",429,"",{"Retry-After":"1"},None)
        with patch.object(image_service.time,"time",return_value=1000) as clock, \
                patch.object(image_service,"fetch",side_effect=[throttle(),b"a",throttle()]) as fetch, \
                patch.object(image_service,"decode",return_value=png(1)):
            self.assertTrue(agent.process())
            clock.return_value=1045
            self.assertFalse(agent.process())
            for clock.return_value in (1046,1092):
                self.assertTrue(agent.process())
            clock.return_value=1200
            self.assertFalse(agent.process())
            self.assertEqual(fetch.call_count,3)
            self.assertEqual(json.loads(self.call("/jobs/latest")[1])["image_state"],"failed")

    def test_quota_without_clear_short_delay_stops(self):
        for number,delay in enumerate((None,"0","bad","121","9"*5000)):
            key=str(number)*36
            self.call("/images/"+key,b"boat",consent=True)
            headers={} if delay is None else {"Retry-After":delay}
            throttle=urllib.error.HTTPError("",429,"",headers,None)
            with patch.object(image_service.time,"time",return_value=1000+number*200), \
                    patch.object(image_service,"fetch",side_effect=throttle) as fetch:
                self.assertTrue(agent.process())
                self.assertEqual(json.loads(self.call("/jobs/"+key)[1])["image_state"],"failed")
                fetch.assert_called_once()

    def test_image_subject_review_preserves_unrecognized_details(self):
        original="البحر عند الغروب مع قارب أخضر"
        self.assertEqual(agent.planner.propose("اعمل ٣ صور عن "+original),("images",original))
        for name,(topic,description) in agent.scene_check.IMAGE_PLANS.items():
            self.assertEqual(agent.planner.propose("اعملي ٣ صور مختلفة عن "+name),("images",description))
            self.assertEqual(agent.scene_check.subject(description),topic)
        self.assertIsNone(agent.scene_check.subject(original))

    def test_image_subject_fails_before_network_or_storage(self):
        visual=agent.planner.propose("صور عن البحر")[1]
        for index,missing in enumerate((True,False)):
            key=str(index)*36
            self.call("/images/"+key,visual.encode(),consent=True)
            with patch.object(agent.scene_check,"session",side_effect=agent.scene_check.Unavailable() if missing else None), \
                    patch.object(agent.scene_check,"check",side_effect=agent.scene_check.Mismatch()) as check, \
                    patch.object(image_service,"fetch",return_value=b"x") as fetch, \
                    patch.object(image_service,"decode",return_value=png(1)):
                self.assertTrue(agent.process())
                if missing:
                    fetch.assert_not_called()
                else:
                    check.assert_called_once_with(png(1),"beach")
                self.assertEqual(self.call("/artifacts/"+key+"/images.zip")[0],404)
                self.assertFalse(list(Path(agent.DB+".files").rglob("*.png")))

    def test_image_subject_rechecked_after_reopen(self):
        visual=agent.planner.propose("صور عن البحر عند الغروب")[1]
        self.call("/images/"+self.job,visual.encode(),consent=True)
        with patch.object(agent.scene_check,"session"),patch.object(agent.scene_check,"check") as check, \
                patch.object(image_service.time,"time",return_value=1000) as clock, \
                patch.object(image_service,"fetch",return_value=b"x") as fetch, \
                patch.object(image_service,"decode",side_effect=[png(1),png(2),png(3)]):
            self.assertTrue(agent.process())
            agent.init()
            for second in (1046,1092):
                clock.return_value=second
                self.assertTrue(agent.process())
            self.assertEqual(fetch.call_count,3)
            self.assertEqual(check.call_count,6)
            self.assertEqual(json.loads(self.call("/jobs/latest")[1])["delivery"]["scene_subject"],"beach")

    def test_arabic_custom_project_review(self):
        for verb,formula in [("زائد","x+y"),("ناقص","x-y"),("ضرب","x*y"),("تقسيم","x/y"),
                             ("مقسومة على","x/y"),("في","x*y")]:
            text="اعملي مشروع حاسبة النتيجة تساوي العدد الأول "+verb+" العدد الثاني"
            code,data=self.call("/jobs/"+self.job,text.encode(),plan=True)
            plan=json.loads(data)
            self.assertEqual((code,plan["action"]),(200,"calculator"))
            self.assertEqual(plan["result"],"حاسبة النتيجة | العدد الأول | العدد الثاني | "+formula)
        self.assertFalse(agent.process())
        self.assertEqual(self.call("/jobs/"+self.job)[0],404)

    def test_variable_project_delivery(self):
        import importlib.util
        if not importlib.util.find_spec("wasmtime"):
            self.skipTest("Install requirements-calculator.txt")
        import wasmtime
        for phrase, formula in (("الطول ضرب العرض ضرب الارتفاع", "x*y*z"),
                                ("السعر ناقص الخصم زائد الشحن", "x-y+z")):
            self.assertEqual(agent.planner.propose("حاسبة تجريبية تساوي "+phrase)[1].split("|")[-1].strip(),formula)
        text = "اعملي مشروع حاسبة ربح الرحلة تساوي الإيرادات ناقص الكمية ضرب التكلفة ناقص النقل ناقص الرسوم زائد المكافأة"
        code, raw = self.call("/jobs/"+self.job, text.encode(), plan=True)
        plan = json.loads(raw)
        self.assertEqual((code, plan["action"]), (200, "calculator"))
        spec = plan["result"]
        self.assertTrue(spec.endswith(" | x-y*z-a-b+c"))
        self.assertFalse(agent.process())
        self.assertEqual(self.call("/projects/"+self.job, spec.encode())[0], 202)
        self.assertTrue(agent.process())
        path = "/artifacts/"+self.job+"/project.zip"
        self.assertEqual(self.call(path, owner=False)[0], 401)
        code, data = self.call(path)
        self.assertEqual(code, 200)
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(archive.read("index.html").count(b"<input "), 6)
            self.assertEqual(archive.read("tests.csv").splitlines()[0], b"x,y,z,a,b,c,result")
            store = wasmtime.Store()
            module = wasmtime.Module(store.engine, archive.read("calculator.wasm"))
            self.assertFalse(module.imports)
            calc = wasmtime.Instance(store,module,[]).exports(store)["calculate"]
            self.assertEqual(calc(store, 900., 20., 15., 100., 50., 10.), 460.)
        for invalid in ("x+y", "x+y+z+a+b+c+d", "x+y+z+a+b+c()", "x+y+z+a+b+c/0"):
            with self.assertRaises((ValueError, ArithmeticError)):
                agent.calculator.build(spec.rsplit("|",1)[0]+"|"+invalid, agent.DB+".zip")

    def test_custom_project_ambiguous_or_unsafe(self):
        for expr in ("السعر ناقص الخصم زائد السعر","السعر ناقص السعر","السعر ضرب نسبة الخصم",
                     "السعر ناقص ١٠","الطول ضرب العرض | x+y","الطول زائد <script>","السعر ناقص الخصم ثم الشحن",
                     "الطول ضرب "+("س"*29),"أ زائد ب زائد ج زائد د زائد ه زائد واد زائد ز","الطول تقسيم"):
            self.assertEqual(agent.planner.propose("حاسبة تجريبية تساوي "+expr)[0],"clarify",expr)

    def prepare_beach(self):
        visual=agent.planner.propose("صور عن البحر عند الغروب")[1]
        self.call("/images/"+self.job,visual.encode(),consent=True)
        with patch.object(agent.scene_check,"session"), patch.object(agent.scene_check,"check"), \
                patch.object(image_service.time,"time",return_value=1000) as clock, \
                patch.object(image_service,"fetch",return_value=b"x"), \
                patch.object(image_service,"decode",side_effect=[png(1),png(2),png(3)]):
            for second in (1000,1046,1092):
                clock.return_value=second
                self.assertTrue(agent.process())
        return agent.planner.propose("فيديو إعلاني لرحلة شاطئية")[1]

    def test_campaign_timeout_rechecks_exact_history(self):
        spec=self.prepare_beach()
        key="a"*36
        self.call("/campaigns/"+key,spec.encode(),consent=True)
        with patch.object(agent.scene_check,"session"), patch.object(agent.scene_check,"check") as check, \
                patch.object(image_service,"fetch",side_effect=TimeoutError) as fetch, \
                patch.object(agent.ad_service,"render",return_value=dict(screened=agent.content_filter.POLICY,video_sha256="b"*64)):
            agent.content_filter.check.reset_mock()
            self.assertTrue(agent.process())
            fetch.assert_called_once()
            self.assertEqual(check.call_count,3)
            self.assertEqual(agent.content_filter.check.call_count,3)
        agent.init()
        reply=json.loads(self.call("/jobs/latest")[1])
        self.assertIn("سابقة",reply["result"])
        self.assertEqual(reply["delivery"]["recovery"],dict(source_job=self.job,reason="timeout"))
        self.assertEqual(self.call("/artifacts/"+key+"/images.zip"),self.call("/artifacts/"+self.job+"/images.zip"))

    def test_no_reuse_on_mismatch_unsafe_or_standalone(self):
        spec=self.prepare_beach()
        visual=spec.splitlines()[0]
        with patch.object(agent.scene_check,"session"),patch.object(agent.ad_service,"render") as render, \
                patch.object(image_service,"generate",return_value=(None,"timeout")) as generate:
            cases=[("images",visual,"timeout"),("campaigns",spec,"unsafe"),("campaigns",spec,"http_402"),
                   ("campaigns",agent.planner.propose("فيديو إعلاني لمقهى")[1],"network"),
                   ("campaigns",spec,"http_429")]
            for i,(route,body,reason) in enumerate(cases):
                generate.return_value=(None,reason)
                key=str(i)*36
                self.call("/"+route+"/"+key,body.encode(),consent=True)
                with patch.object(agent.scene_check,"check",side_effect=agent.scene_check.Mismatch()) as check:
                    self.assertTrue(agent.process())
                    self.assertEqual(check.call_count,int(reason=="http_429"))
                self.assertEqual(self.call("/artifacts/"+key+"/images.zip")[0],404)
            render.assert_not_called()

    def test_long_quota_pause_reuses_only_matching_campaign(self):
        spec=self.prepare_beach()
        short="a"*36
        self.call("/images/"+short,b"quota",consent=True)
        throttle=urllib.error.HTTPError("",429,"",{"Retry-After":"600"},None)
        with patch.object(image_service.time,"time",return_value=1200) as clock, \
                patch.object(image_service,"fetch",side_effect=throttle) as fetch:
            self.assertTrue(agent.process())
            fetch.assert_called_once()
            fetch.reset_mock()
            self.call("/images/"+"b"*36,spec.splitlines()[0].encode(),consent=True)
            self.call("/campaigns/"+"c"*36,agent.planner.propose("فيديو إعلاني لمقهى")[1].encode(),consent=True)
            self.call("/campaigns/"+"d"*36,spec.encode(),consent=True)
            agent.init()
            with patch.object(agent.scene_check,"check") as check, \
                    patch.object(agent.ad_service,"render",return_value=dict(screened=agent.content_filter.POLICY,video_sha256="b"*64)):
                self.assertTrue(agent.process())
                self.assertTrue(agent.process())
                self.assertFalse(agent.process())
                self.assertEqual(check.call_count,3)
            result=json.loads(self.call("/jobs/latest")[1])
            self.assertIn("دون إرسال",result["result"])
            self.assertEqual(result["delivery"]["recovery"]["reason"],"quota_pause")
            self.assertEqual(json.loads(self.call("/jobs/"+"c"*36)[1])["image_state"],"waiting")
            self.assertEqual(json.loads(self.call("/jobs/"+"b"*36)[1])["image_state"],"queued")
            clock.return_value=1799
            self.assertFalse(agent.process())
            fetch.assert_not_called()
            clock.return_value=1800
            with patch.object(agent.scene_check,"session"):
                self.assertTrue(agent.process())
            fetch.assert_called_once()

    def test_poster_quota_rebuilds_copy_without_provider(self):
        visual=self.prepare_beach().splitlines()[0]
        path="/images/"+"e"*36
        spec=visual+agent.posters.MARKER+"شمس البحر | رحلة الغروب | احجز الآن"
        self.call("/images/"+"a"*36,b"quota",consent=True)
        throttle=urllib.error.HTTPError("",429,"",{"Retry-After":"600"},None)
        with patch.object(image_service.time,"time",return_value=1200), \
                patch.object(image_service,"fetch",side_effect=throttle) as fetch:
            self.assertTrue(agent.process())
            self.assertEqual(self.call(path,spec.encode(),consent=True)[0],202)
            agent.init()
            with patch.object(agent.scene_check,"check") as check, \
                    patch.object(agent.posters,"compose",side_effect=[png(4),png(5),png(6)]) as compose:
                self.assertFalse(agent.process(reuse_history=False))
                self.assertTrue(agent.process())
                self.assertEqual(check.call_count,3)
                self.assertEqual(compose.call_count,3)
                self.assertEqual(compose.call_args.args[1],["شمس البحر","رحلة الغروب","احجز الآن"])
            fetch.assert_called_once()
            reply=json.loads(self.call("/jobs/latest")[1])
            self.assertIn("دون إرسال",reply["result"])
            info=reply["delivery"]
            self.assertEqual(info["recovery"],dict(source_job=self.job,reason="quota_pause"))
            self.assertTrue(info["poster"])
            route="/artifacts/"+"e"*36+"/images.zip"
            self.assertEqual(self.call(route,owner=False)[0],401)
            status,data=self.call(route)
            self.assertEqual(status,200)
            self.assertEqual(hashlib.sha256(data).hexdigest(),info["archive_sha256"])
            self.assertNotEqual(info["archive_sha256"],info["original_sha256"])

    def test_regular_pause_never_shortcuts_new_campaign(self):
        spec=self.prepare_beach()
        self.call("/campaigns/"+"d"*36,spec.encode(),consent=True)
        with patch.object(image_service.time,"time",return_value=1100), \
                patch.object(image_service,"fetch") as fetch, \
                patch.object(image_service,"recover_campaign") as recover:
            self.assertFalse(agent.process())
            fetch.assert_not_called()
            recover.assert_not_called()

    def test_near_duplicate_not_stored_after_restart(self):
        self.call("/images/"+self.job,b"boat",consent=True)
        agent.content_filter.check.side_effect=[bytes([100])*3072,bytes([100])*3072,bytes([103])*3072]
        with patch.object(image_service.time,"time",return_value=1000) as clock, \
                patch.object(image_service,"fetch",return_value=b"x") as fetch, \
                patch.object(image_service,"decode",side_effect=[png(1),png(2)]):
            self.assertTrue(agent.process())
            agent.init()
            clock.return_value=1046
            self.assertTrue(agent.process())
            self.assertFalse(agent.process())
            self.assertEqual(fetch.call_count,2)
        self.assertIn("متشابهة",json.loads(self.call("/jobs/latest")[1])["result"])
        self.assertEqual(len(list(Path(agent.DB+".files").rglob("*.png"))),1)
        self.assertEqual(self.call("/artifacts/"+self.job+"/images.zip")[0],404)

    def test_recovery_rejects_near_duplicate_history(self):
        spec=self.prepare_beach()
        key="a"*36
        self.call("/campaigns/"+key,spec.encode(),consent=True)
        agent.content_filter.check.side_effect=[bytes([100])*3072,bytes([200])*3072,bytes([104])*3072]
        with patch.object(image_service,"generate",return_value=(None,"timeout")), \
                patch.object(agent.scene_check,"check"),patch.object(agent.ad_service,"render") as render:
            self.assertTrue(agent.process())
            render.assert_not_called()
        self.assertEqual(self.call("/artifacts/"+key+"/ad.mp4")[0],404)

    def test_preview_invalid_or_incomplete(self):
        for data in (b"",b"x"*3071,None):
            with self.assertRaises(agent.content_filter.Unavailable):
                image_service.distinct_preview(data,[])

    def test_classic_free_slot_preserved_across_restart(self):
        self.call("/images/"+self.job,b"boat",consent=True)
        limits=[urllib.error.HTTPError("",code,"",{"Retry-After":"65"},None) for code in (402,429)]
        with patch.object(image_service.time,"time",return_value=1000) as clock, \
                patch.object(image_service,"fetch",side_effect=limits) as fetch:
            self.assertTrue(agent.process())
            agent.init()
            reply=json.loads(self.call("/jobs/latest")[1])
            self.assertIn("حدّ الطلبات",reply["progress_text"])
            self.assertEqual(reply["image_progress"]["retry_after"],65)
            clock.return_value=1064
            self.assertFalse(agent.process())
            clock.return_value=1065
            self.assertTrue(agent.process())
            self.assertEqual(fetch.call_args_list[0],fetch.call_args_list[1])
            self.assertEqual(json.loads(self.call("/jobs/latest")[1])["image_state"],"failed")
            clock.return_value=1200
            self.assertFalse(agent.process())
            self.assertEqual(fetch.call_count,2)

    def test_classic_payment_without_positive_delay_never_retried(self):
        for index,value in enumerate(("0","bad","-1")):
            key=str(index)*36
            self.call("/images/"+key,b"boat",consent=True)
            error=urllib.error.HTTPError("",402,"",{"Retry-After":value},None)
            with patch.object(image_service.time,"time",return_value=1000+index*100), \
                    patch.object(image_service,"fetch",side_effect=error) as fetch:
                self.assertTrue(agent.process())
                self.assertIn("الدفع",json.loads(self.call("/jobs/latest")[1])["result"])
                fetch.assert_called_once()

    def test_service_review_blocks_before_image_slot(self):
        with patch.object(image_service,"fetch") as fetch:
            for key,reason in (("a"*36,"docs_changed"), ("b"*36,"docs_unavailable")):
                self.review.return_value = reason
                self.call("/images/"+key,b"boat",consent=True)
                self.assertTrue(agent.process())
                reply=json.loads(self.call("/jobs/"+key)[1])
                self.assertEqual(reply["image_state"],"failed")
                self.assertEqual(reply["result"],image_service.failure_message(reason))
            with transaction(agent.DB) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM image_attempts").fetchone()[0],0)
            fetch.assert_not_called()

    def test_restart_immediately_after_quota_response(self):
        self.call("/images/"+self.job,b"boat",consent=True)
        def throttle():
            return urllib.error.HTTPError("",429,"",{"Retry-After":"75"},None)
        with patch.object(image_service.time,"time",return_value=1000) as clock, \
                patch.object(image_service,"fetch",side_effect=[throttle(),throttle()]) as fetch:
            # Exit after the HTTP response commits, before process() can run again.
            with transaction(agent.DB) as db:
                db.execute("UPDATE images SET state='running'")
            self.assertEqual(image_service.generate(agent.DB,self.job,"boat"), (None,"waiting"))
            agent.init()
            reply=json.loads(self.call("/jobs/latest")[1])
            self.assertEqual(reply["image_state"],"waiting")
            self.assertEqual(reply["image_progress"]["retry_after"],75)
            clock.return_value=1074
            self.assertFalse(agent.process())
            clock.return_value=1075
            self.assertTrue(agent.process())
            agent.init()
            clock.return_value=1300
            self.assertFalse(agent.process())
            self.assertEqual(fetch.call_count,2)
            self.assertEqual(fetch.call_args_list[0],fetch.call_args_list[1])
            self.assertEqual(json.loads(self.call("/jobs/latest")[1])["image_state"],"failed")

    def test_restart_mid_batch_after_service_outage(self):
        self.call("/images/"+self.job,b"boat",consent=True)
        outage=urllib.error.HTTPError("",503,"",{"Retry-After":"60"},None)
        with patch.object(image_service.time,"time",return_value=1000) as clock, \
                patch.object(image_service,"fetch",side_effect=[b"a",outage,b"b",b"c"]) as fetch, \
                patch.object(image_service,"decode",side_effect=[png(1),png(2),png(3)]):
            self.assertTrue(agent.process())
            clock.return_value=1046
            with transaction(agent.DB) as db:
                db.execute("UPDATE images SET state='running'")
            self.assertEqual(image_service.generate(agent.DB,self.job,"boat"), (None,"waiting"))
            agent.init()
            clock.return_value=1105
            self.assertFalse(agent.process())
            for clock.return_value in (1106,1152):
                self.assertTrue(agent.process())
            self.assertEqual(fetch.call_count,4)
            self.assertEqual(fetch.call_args_list[1],fetch.call_args_list[2])
            self.assertNotEqual(fetch.call_args_list[0],fetch.call_args_list[2])
            self.assertEqual(self.call("/artifacts/"+self.job+"/images.zip")[0],200)

    def test_restart_after_part_commit_and_before_packaging(self):
        self.call("/images/"+self.job,b"boat",consent=True)
        with patch.object(image_service,"fetch",return_value=b"test") as fetch, \
                patch.object(image_service,"decode",side_effect=[png(1),png(2),png(3)]), \
                patch.object(image_service.time,"time",return_value=1000) as clock:
            for index in range(3):
                clock.return_value = 1000 + 46*index
                with transaction(agent.DB) as db:
                    db.execute("UPDATE images SET state='running'")
                # Simulate process exit before the worker writes the final job state.
                image_service.generate(agent.DB,self.job,"boat")
                agent.init()
                if index < 2:
                    self.assertFalse(agent.process())
            with transaction(agent.DB) as db:
                db.execute("INSERT INTO image_limits VALUES(?,?)",(image_service.CLASSIC.name,9000))
            agent.content_filter.check.reset_mock()
            self.assertTrue(agent.process())
            self.assertEqual(agent.content_filter.check.call_count,3)
            self.assertEqual(fetch.call_count,3)
            self.assertEqual(self.call("/artifacts/"+self.job+"/images.zip")[0],200)

    def test_uncertain_second_attempt_never_resubmitted(self):
        self.call("/images/"+self.job,b"boat",consent=True)
        with patch.object(image_service,"fetch",return_value=b"test") as fetch, \
                patch.object(image_service,"decode",return_value=png(1)):
            agent.process()
            with transaction(agent.DB) as db:
                db.execute("UPDATE images SET state='running'")
                db.execute("INSERT INTO image_attempts VALUES(?,1,0,'started')",(self.job,))
            agent.init()
            self.assertTrue(agent.process())
            fetch.assert_called_once()
            self.assertEqual(json.loads(self.call("/jobs/latest")[1])["image_state"],"failed")

    def test_campaign_reuses_only_original_matching_shots(self):
        spec = agent.planner.propose("فيديو إعلاني لمقهى")[1]
        self.call("/campaigns/"+self.job,spec.encode(),consent=True)
        video = dict(provider="FFmpeg",screened=agent.content_filter.POLICY,video_sha256="c"*64)
        with patch.object(agent.scene_check,"session"), patch.object(agent.scene_check,"check"), \
                patch.object(image_service,"fetch",return_value=b"test") as fetch, \
                patch.object(image_service,"decode",side_effect=[png(1),png(2),png(3)]), \
                patch.object(image_service.time,"time",return_value=1000) as clock, \
                patch.object(agent.ad_service,"render",side_effect=lambda *args: video.copy()) as render:
            for second in (1000,1046,1092):
                clock.return_value=second
                self.assertTrue(agent.process())
            clock.return_value=1200
            fetch.side_effect = TimeoutError
            custom = agent.planner.propose("فيديو إعلاني لمقهى | قهوة الصباح | اطلب الآن")[1]
            for letter in "ab":
                self.call("/campaigns/"+letter*36,custom.encode(),consent=True)
                self.assertTrue(agent.process())
                reply=json.loads(self.call("/jobs/latest")[1])
                self.assertEqual(reply["delivery"]["recovery"]["source_job"],self.job)
                self.assertEqual(render.call_args.args[-1],"مقهى | قهوة الصباح | اطلب الآن")
                clock.return_value+=50
            with transaction(agent.DB) as db:
                db.execute("DELETE FROM image_parts WHERE id=? AND idx=1",(self.job,))
            self.call("/campaigns/"+"d"*36,custom.encode(),consent=True)
            self.assertTrue(agent.process())
            self.assertEqual(json.loads(self.call("/jobs/latest")[1])["image_state"],"failed")
            self.assertEqual(render.call_count,3)

    def test_local_tool_failure_consumes_no_slot(self):
        self.probe.return_value = "encoder_unavailable"
        spec = agent.planner.propose("فيديو إعلاني لمقهى")[1]
        self.assertEqual(self.call("/campaigns/"+self.job,spec.encode(),consent=True)[0],202)
        with patch.object(agent.scene_check,"session"), patch.object(image_service,"fetch") as fetch:
            self.assertTrue(agent.process())
            self.probe.assert_called_once_with(True)
            self.assertIn("FFprobe",json.loads(self.call("/jobs/latest")[1])["result"])
            self.probe.return_value = "decoder_unavailable"
            self.call("/images/"+"a"*36,b"sea",consent=True)
            self.assertTrue(agent.process())
            self.probe.assert_called_with(False)
            self.assertIn("JDK",json.loads(self.call("/jobs/latest")[1])["result"])
            fetch.assert_not_called()
        with transaction(agent.DB) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM image_attempts").fetchone()[0],0)
            self.assertEqual(image_service.blocked_until(db),0)

    def test_arabic_poster_approval_and_private_copy(self):
        import shutil
        from unittest.mock import ANY
        request = "اعملي ٣ صور إعلانية لمقهى | بن الصباح | قهوة طازجة | زرنا اليوم"
        action,spec = agent.planner.propose(request)
        self.assertEqual(action,"images")
        self.assertIn("نص محلي",spec)
        visual = agent.scene_check.TEMPLATES["مقهى"][1]
        path = "/images/"+self.job
        self.assertEqual(self.call(path,spec.encode())[0],403)
        self.assertEqual(self.call(path,(spec+" | زائد").encode(),consent=True)[0],400)
        if not agent.ad_service.FONT.is_file() or not shutil.which("ffmpeg"):
            self.skipTest("Requires FFmpeg and Noto Arabic")
        from PIL import Image
        frames = []
        for color in ("green","blue","red"):
            buffer = io.BytesIO()
            Image.new("RGBA",(512,512),color).save(buffer,format="PNG")
            frames.append(buffer.getvalue())
        self.assertEqual(self.call(path,spec.encode(),consent=True)[0],202)
        with patch.object(agent.scene_check,"session"), patch.object(agent.scene_check,"check"), \
                patch.object(image_service,"fetch",return_value=b"jpeg") as fetch, \
                patch.object(image_service,"decode",side_effect=frames), \
                patch.object(image_service.time,"time",return_value=1000) as clock:
            for second in (1000,1046,1092):
                clock.return_value=second
                self.assertTrue(agent.process())
            self.assertEqual(fetch.call_count,3)
            for call in fetch.call_args_list:
                self.assertEqual(call.args,(visual,ANY))
        info=json.loads(self.call("/jobs/latest")[1])["delivery"]
        self.assertTrue(info["poster"])
        route="/artifacts/"+self.job+"/images.zip"
        self.assertEqual(self.call(route,owner=False)[0],401)
        status,body=self.call(route)
        self.assertEqual(status,200)
        self.assertEqual(hashlib.sha256(body).hexdigest(),info["archive_sha256"])
        with zipfile.ZipFile(io.BytesIO(body)) as z:
            self.assertEqual(len(z.namelist()),3)
            for name,frame in zip(z.namelist(),frames):
                with Image.open(io.BytesIO(z.read(name))) as result, Image.open(io.BytesIO(frame)) as source:
                    self.assertEqual(result.size,(512,704))
                    self.assertEqual(result.crop((0,0,512,512)).tobytes(),source.tobytes())

        import on_demand
        with patch.object(image_service, "fetch") as retry, patch.object(agent.scene_check,"check"):
            self.assertEqual(on_demand.run(request.replace("زرنا اليوم","اطلب الآن"),offline=True),0)
            retry.assert_not_called()
        revised=json.loads(self.call("/jobs/latest")[1])["delivery"]
        self.assertEqual(revised["original_sha256"],info["original_sha256"])
        self.assertNotEqual(revised["archive_sha256"],info["archive_sha256"])

        changed=spec.replace("زرنا اليوم","عرض اليوم")
        self.assertEqual(self.call("/images/"+"e"*36,changed.encode(),consent=True)[0],202)
        with patch.object(agent.scene_check,"session"), patch.object(agent.scene_check,"check"), \
                patch.object(image_service,"fetch",side_effect=TimeoutError) as failed:
            self.assertTrue(agent.process())
            failed.assert_called_once_with(visual,ANY)
        recovered=json.loads(self.call("/jobs/latest")[1])["delivery"]
        self.assertEqual(recovered["recovery"],dict(source_job=self.job,reason="timeout"))
        self.assertEqual(recovered["original_sha256"],info["original_sha256"])
        self.assertTrue(recovered["poster"])
        self.assertNotIn(recovered["archive_sha256"],[info["archive_sha256"],revised["archive_sha256"]])

    def test_poster_clarification_without_public_copy(self):
        for request in ("صورة إعلان لمقهى","صورتين للبحر","٥ صور للبحر",
                        "صور إعلانية لمقهى | عنوان","صور إعلانية لمقهى | اسم | وصف | نص: غير صالح",
                        "صور إعلان لمنتج غير معروف | عنوان | وصف | اطلب الآن",
                        "صور عن البحر | اسم | وصف | طلب"):
            self.assertEqual(agent.planner.propose(request)[0],"clarify")
