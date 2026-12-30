import hashlib, io, zipfile, urllib.error
import http.client
import json
import sqlite3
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
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        config = patch.multiple(agent, DB=temporary.name+"/jobs.sqlite", TOKEN="owner")
        config.start()
        self.addCleanup(config.stop)
        agent.init()
        server = agent.ThreadingHTTPServer(("127.0.0.1", 0),agent.Handler)
        self.port = server.server_port
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

    def call(self, path, body=None, owner=True, consent=False):
        headers = {"Authorization":"Bearer owner" if owner else "Bearer wrong"}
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
                patch.object(image_service.time,"sleep") as wait:
            self.assertTrue(agent.process())
            self.assertEqual(wait.call_count,2)
            self.assertEqual(fetch.call_count,3)
            self.assertEqual(self.call(request,b"boat",consent=True)[0],200)
            self.assertFalse(agent.process())
        records = json.loads(self.call("/jobs/latest")[1])["delivery"]["artifacts"]
        self.assertEqual(len(records),3)
        url = "/artifacts/"+self.job+"/images.zip"
        self.assertEqual(self.call(url,owner=False)[0],401)
        status,data = self.call(url)
        self.assertEqual(status,200)
        self.assertEqual(hashlib.sha256(data).hexdigest(),json.loads(self.call("/jobs/latest")[1])["delivery"]["archive_sha256"])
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
        with patch.object(image_service,"fetch",side_effect=errors) as fetch, patch.object(image_service.time,"sleep") as wait:
            agent.process()
            wait.assert_any_call(60)
            self.assertEqual(fetch.call_count,2)
        self.assertEqual(json.loads(self.call("/jobs/latest")[1])["image_state"],"failed")

    def test_interrupted_no_resubmit(self):
        self.call("/images/"+self.job,b"boat",consent=True)
        with sqlite3.connect(agent.DB) as db:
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
        with sqlite3.connect(agent.DB) as db:
            db.execute("INSERT INTO jobs(id,prompt,result) VALUES(?,?,?)",(self.job,"boat","ready"))
            db.execute("INSERT INTO images VALUES(?, 'ready', '{}')",(self.job,))
        self.assertEqual(self.call(route,b"invalid")[0],400)
        self.assertEqual(self.call(route,title)[0],202)
        self.assertEqual(self.call("/follow/"+ad+"/"+self.job,title)[0],409)
        url="/artifacts/"+ad+"/ad.mp4"
        self.assertEqual(self.call(url)[0],404)
        store=ArtifactStore(agent.DB+".files")
        record=store.save(ad,"ad.mp4",b"sample"*20,"video")
        with patch.object(agent.ad_service,"render",return_value=dict(video_sha256=record["sha256"],artifacts=[record])) as render:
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
        with sqlite3.connect(agent.DB) as db:
            ci_relay.add_media(db,store)
            key=db.execute("SELECT id FROM jobs ORDER BY rowid DESC LIMIT 1").fetchone()[0]
            history=agent.recent_history(db,key)
        self.assertEqual(len(history),2)
        for turn,field,name in zip(history,["archive_sha256","video_sha256"],["images.zip","ad.mp4"]):
            path="/artifacts/"+turn["id"]+"/"+name
            self.assertEqual(self.call(path,owner=False)[0],401)
            status,data=self.call(path)
            self.assertEqual(status,200)
            self.assertEqual(turn["delivery"],{field:hashlib.sha256(data).hexdigest()})
        self.assertEqual(self.call("/artifacts/"+history[0]["id"]+"/ad.mp4")[0],404)
