import hashlib
import http.client
import importlib.util
import io
import json
from pathlib import Path
import ssl
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import uuid
import zipfile

import agent
import owner_session


class OwnerSession(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        settings = patch.multiple(agent, DB=str(self.root/"jobs.sqlite"), TOKEN="other-owner")
        settings.start()
        self.addCleanup(settings.stop)

    def test_cancel_before_access(self):
        with patch.object(owner_session,"create") as create:
            owner_session.run(self.root,"127.0.0.1",False,lambda _: "لا")
            create.assert_not_called()
        self.assertFalse(list(self.root.iterdir()))
        for address in ("0.0.0.0","203.0.113.5"):
            with self.assertRaises(ValueError):
                owner_session.create(address,0)

    def test_shutdown_drains_active_step_before_unlock(self):
        create = owner_session.create
        started = threading.Event()
        release = threading.Event()
        finished = threading.Event()
        def step():
            started.set()
            release.wait(5)
            finished.set()
            return True

        def serve(server, qr, start):
            start()
            started.wait(5)

        with patch.object(agent, "process", side_effect=step) as process, \
                patch.object(owner_session.pairing_window, "serve", side_effect=serve):
            runner = threading.Thread(target=owner_session.run,
                args=(self.root, "127.0.0.1", False, lambda _: "نعم"))
            with patch.object(owner_session, "create", side_effect=lambda address: create(address, 0)):
                runner.start()
                try:
                    self.assertTrue(started.wait(5))
                    runner.join(0.2)
                    self.assertTrue(runner.is_alive())
                    with self.assertRaises(SystemExit):
                        with owner_session.owner_runtime.exclusive(self.root):
                            self.fail("worker lock released during save")
                finally:
                    release.set()
                    runner.join(5)
            self.assertTrue(finished.is_set())
            self.assertFalse(runner.is_alive())
            process.assert_called_once_with()

    def open_session(self):
        agent.init()
        server = owner_session.create("127.0.0.1",0)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.shutdown)
        self.assertTrue(3590 < server.deadline-time.monotonic() <= 3600)
        return server

    def request(self, server, path, data=None, token=None, source="127.0.0.1", plan=False):
        client = http.client.HTTPSConnection(*server.server_address, timeout=10,
            context=ssl._create_unverified_context(),source_address=(source,0))
        try:
            client.connect()
            self.assertEqual(hashlib.sha256(client.sock.getpeercert(True)).hexdigest(),server.pairing.split(".")[1])
            headers = {"Authorization":"Bearer "+(token or server.token),"X-Recent-Jobs":"1"}
            if plan:
                headers["X-Plan"]="arabic-v1"
            client.request("PUT" if data else "GET",path,data.encode() if data else None,headers)
            response=client.getresponse()
            return response.status,response.read()
        finally:
            client.close()

    def test_expiry_rotation_and_consent(self):
        server=self.open_session()
        key=str(uuid.uuid4())
        self.assertEqual(self.request(server,"/images/"+key,"sea")[0],403)
        self.assertEqual(self.request(server,"/jobs/latest",token="other-owner")[0],401)
        self.assertEqual(self.request(server,"/jobs/"+key,"قائمة خبز، حليب")[0],202)
        self.assertTrue(agent.process())
        server.deadline=0
        self.assertEqual(self.request(server,"/jobs/latest")[0],401)
        self.assertEqual(self.request(server,"/jobs/"+str(uuid.uuid4()),"new")[0],401)
        new=self.open_session()
        self.assertNotEqual(server.pairing,new.pairing)
        self.assertEqual(self.request(new,"/jobs/latest",token=server.token)[0],401)
        self.assertEqual(json.loads(self.request(new,"/jobs/latest")[1])["id"],key)

    @unittest.skipUnless(importlib.util.find_spec("wasmtime"),"Install requirements-calculator.txt")
    def test_two_way_projects(self):
        server=self.open_session()
        worker=threading.Thread(target=owner_session.work,args=(server,),daemon=True)
        worker.start()
        def stop():
            server.deadline=0
            agent.wake.set()
            worker.join(10)
            self.assertFalse(worker.is_alive())
        self.addCleanup(stop)
        notices=[]
        server.notify=notices.append
        previous=None
        for sender,recipient in (("127.0.0.1","127.0.0.2"),("127.0.0.2","127.0.0.1")):
            key=str(uuid.uuid4())
            text="حاسبة الخصم" if previous is None else "فواتير باسم متجر الورد"
            code,body=self.request(server,"/jobs/"+key,text,source=sender,plan=True)
            self.assertEqual(code,200)
            proposal=json.loads(body)
            self.assertEqual(proposal["action"],"calculator")
            self.assertEqual(self.request(server,"/projects/"+key,proposal["result"],source=sender)[0],202)
            for _ in range(100):
                code,body=self.request(server,"/jobs/latest",source=recipient)
                if code==200:
                    break
                time.sleep(0.05)
            self.assertEqual(code,200)
            reply=json.loads(body)
            self.assertEqual(reply["id"],key)
            if previous:
                self.assertEqual(reply["history"][-1]["id"],previous)
            path="/artifacts/"+key+"/project.zip"
            self.assertEqual(self.request(server,path,token="wrong",source=recipient)[0],401)
            # Replaying an accepted job from another peer must not change its origin.
            self.assertEqual(self.request(server,"/projects/"+key,proposal["result"],source=recipient)[0],200)
            self.assertFalse(notices)
            code,data=self.request(server,path,source=recipient)
            self.assertEqual(code,200)
            self.assertEqual(hashlib.sha256(data).hexdigest(),reply["delivery"]["project_sha256"])
            with zipfile.ZipFile(io.BytesIO(data)) as project:
                self.assertIsNone(project.testzip())
                self.assertIn("index.html",project.namelist())
            self.assertEqual(self.request(server,path,source=sender)[0],200)
            digest=hashlib.sha256(data).hexdigest()
            for _ in range(100):
                if len(notices)==2:
                    break
                time.sleep(.01)
            self.assertCountEqual(notices, [
                f"أرسل المحرك project.zip • {relation} • SHA-256 {digest}"
                for relation in ("نفس عنوان الطلب","عنوان مختلف عن عنوان الطلب")])
            notices.clear()
            previous=key
        rotated=self.open_session()
        rotated.notify=notices.append
        self.assertEqual(self.request(rotated,path)[0],200)
        rotated.shutdown()
        rotated.server_close()
        self.assertEqual(notices,[f"أرسل المحرك project.zip • عنوان الطلب غير معروف في الجلسة • SHA-256 {digest}"])
