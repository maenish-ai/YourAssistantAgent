from concurrent.futures import ThreadPoolExecutor
import hashlib
import http.client
import json
from pathlib import Path
import socket
from job_store import transaction
import ssl
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch
import uuid

import agent
import create_once
import image_service


class CreationSession(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        config = patch.multiple(agent, DB=str(self.root / "jobs.sqlite"), TOKEN="old-token")
        config.start()
        self.addCleanup(config.stop)
        agent.init()
        self.old = str(uuid.uuid4())
        self.key = str(uuid.uuid4())
        with transaction(agent.DB) as db:
            db.execute("INSERT INTO jobs VALUES(?, 'private','private',NULL)", (self.old,))
        cert, key = self.root / "test.crt", self.root / "test.key"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                        "-subj", "/CN=localhost", "-addext", "subjectAltName=IP:127.0.0.1",
                        "-days", "1", "-keyout", str(key), "-out", str(cert)],
                       check=True, stderr=subprocess.DEVNULL)
        self.server = create_once.create("127.0.0.1", 0, cert, key)
        self.addCleanup(self.server.server_close)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.shutdown)
        self.context = ssl.create_default_context(cafile=str(cert))

    def call(self, path, data=None, consent=False, token=None, source=None):
        headers = {"Authorization":"Bearer " + (token or self.server.token),
                   "X-Recent-Jobs":"1", "X-Plan":"arabic-v1"}
        if consent:
            headers["X-Public-Consent"] = image_service.CONSENT
        client = http.client.HTTPSConnection(*self.server.server_address, context=self.context, timeout=10, source_address=source)
        try:
            client.request("PUT" if data else "GET", path, data.encode() if data else None, headers)
            reply = client.getresponse()
            return reply.status, reply.read()
        finally:
            client.close()

    def test_plan_consent_and_scope(self):
        path = "/jobs/" + self.key
        self.assertEqual(self.call(path, "صور عن البحر", token="old-token")[0], 401)
        self.assertEqual(self.call("/jobs/latest")[0], 404)
        plan = json.loads(self.call(path, "اعملي فيديو إعلاني لمقهى على البحر")[1])
        self.assertEqual(plan["action"], "campaign")
        route = "/campaigns/" + self.key
        self.assertEqual(self.call(route, plan["result"])[0], 403)
        self.assertIsNone(self.server.job)
        self.assertEqual(self.call("/projects/" + self.old, "private")[0], 409)
        self.assertEqual(self.call(route, plan["result"], True)[0], 202)
        self.assertTrue(self.server.accepted.wait(2))
        self.assertEqual(self.call(route, plan["result"], True)[0], 202)
        self.assertEqual(self.call(route, "wrong", True)[0], 400)
        self.assertEqual(self.call("/images/" + self.key, "other", True)[0], 409)
        self.assertEqual(self.call("/jobs/" + self.old)[0], 404)
        self.assertEqual(self.call("/artifacts/" + self.old + "/images.zip")[0], 404)
        self.assertEqual(self.call("/follow/" + self.key + "/" + self.old, "test")[0], 405)
        latest = json.loads(self.call("/jobs/latest")[1])
        self.assertEqual(latest["id"], self.key)
        self.assertNotIn("history", latest)
        self.server.deadline = 0
        self.assertEqual(self.call(path)[0], 410)
        self.assertEqual(self.call(route, plan["result"], True)[0], 410)

    def test_race(self):
        with ThreadPoolExecutor(2) as pool:
            statuses = list(pool.map(lambda key: self.call("/images/" + key, "sea", True)[0],
                                     [self.key, str(uuid.uuid4())]))
        self.assertEqual(sorted(statuses), [202,409])

    def test_project_download(self):
        try:
            import wasmtime
        except ImportError:
            self.skipTest("Wasmtime not installed")
        plan = json.loads(self.call("/jobs/" + self.key, "حاسبة الخصم")[1])
        self.assertEqual(plan["action"], "calculator")
        self.assertEqual(self.call("/projects/" + self.key, plan["result"])[0], 202)
        self.assertTrue(self.server.accepted.wait(2))
        create_once.execute(self.server)
        data = json.loads(self.call("/jobs/latest")[1])
        self.assertEqual(data["id"], self.key)
        self.assertNotIn("history", data)
        notices = []
        delivered = threading.Event()
        def report(message):
            notices.append(message)
            delivered.set()
        self.server.notify = report
        route = "/artifacts/" + self.key + "/project.zip"
        self.assertEqual(self.call(route, token="old-token")[0], 401)
        self.assertEqual(self.call(route.replace("project.zip","ad.mp4"))[0], 404)
        self.assertEqual(notices, [])
        status, body = self.call(route)
        self.assertTrue(delivered.wait(2))
        self.assertIn("نفس عنوان الطلب", notices[0])
        self.assertEqual(status, 200)
        self.assertEqual(hashlib.sha256(body).hexdigest(), data["delivery"]["project_sha256"])
        self.assertEqual(body, (self.root / self.key / "project.zip").read_bytes())

        with socket.socket() as probe:
            try:
                probe.bind(("127.0.0.2", 0))
            except OSError:
                self.skipTest("Second loopback address unavailable")
        other = ("127.0.0.2", 0)
        # A retry from the receiver must not overwrite the original sender.
        self.call("/projects/" + self.key, plan["result"], source=other)
        self.assertEqual(json.loads(self.call("/jobs/latest", source=other)[1])["id"], self.key)
        delivered.clear()
        self.assertEqual(self.call(route, source=other), (200, body))
        self.assertTrue(delivered.wait(2))
        self.assertEqual(len(notices), 2)
        self.assertIn("عنوان شبكة مختلف", notices[1])
        self.assertIn(data["delivery"]["project_sha256"], notices[1])
        for private in [self.server.token, self.key, "127.0.", plan["result"]]:
            self.assertNotIn(private, notices[1])

    def test_invoice_delivery(self):
        import base64
        import io
        import zipfile
        try:
            import wasmtime
        except ImportError:
            self.skipTest("Wasmtime not installed")
        path = "/jobs/" + self.key
        bad = json.loads(self.call(path, "فواتير باسم <script>")[1])
        self.assertEqual(bad["action"], "clarify")
        plan = json.loads(self.call(path, "اعملي برنامج فواتير باسم متجر الورد")[1])
        self.assertEqual(plan["action"], "calculator")
        self.assertEqual(self.call("/projects/" + self.key, plan["result"])[0], 202)
        create_once.execute(self.server)
        result = json.loads(self.call("/jobs/latest")[1])
        status, blob = self.call("/artifacts/" + self.key + "/project.zip")
        self.assertEqual(status, 200)
        self.assertEqual(hashlib.sha256(blob).hexdigest(), result["delivery"]["project_sha256"])
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            page = z.read("index.html")
            self.assertIn("متجر الورد".encode(), page)
            self.assertIn(base64.b64encode(z.read("calculator.wasm")), page)
            self.assertEqual(len(z.read("tests.csv").splitlines()), 5)
            self.assertIn(b"99999,999999999,99998999900001", z.read("tests.csv"))

    def test_owner_resume_is_opt_in_and_scoped(self):
        with transaction(agent.DB) as db:
            db.execute("INSERT INTO jobs(id,prompt) VALUES(?,?)",(self.key,"boat"))
            db.execute("INSERT INTO images VALUES(?,'waiting',NULL)",(self.key,))
        with self.assertRaises(ValueError):
            create_once.resume(self.server,self.old,lambda _: "نعم")
        self.assertFalse(create_once.resume(self.server,self.key,lambda _: "لا"))
        self.assertFalse(self.server.accepted.is_set())
        self.assertTrue(create_once.resume(self.server,self.key,lambda _: "نعم"))
        self.assertEqual(self.call("/jobs/latest",token="old-token")[0],401)
        self.assertEqual(json.loads(self.call("/jobs/latest")[1])["id"],self.key)
        self.assertEqual(self.call("/jobs/"+self.old)[0],404)
        self.assertEqual(self.call("/images/"+str(uuid.uuid4()),"boat",True)[0],409)

    def test_no_free_slot_before_expiry_keeps_session_available(self):
        import time
        path = "/jobs/" + self.key
        with transaction(agent.DB) as db:
            db.execute("INSERT INTO image_limits VALUES(?,?)",(image_service.CLASSIC.name,time.time()+900))
        for request in ("صور عن البحر","فيديو إعلاني لمقهى"):
            plan = json.loads(self.call(path,request)[1])
            self.assertEqual(plan["action"],"clarify")
            self.assertIn("جلسة جديدة",plan["result"])
            self.assertIsNone(self.server.job)
        self.assertEqual(json.loads(self.call(path,"حاسبة الخصم")[1])["action"],"calculator")
        with transaction(agent.DB) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM image_attempts").fetchone()[0],0)
            db.execute("UPDATE image_limits SET until=?",(time.time()+60,))
        self.assertEqual(json.loads(self.call(path,"صور عن البحر")[1])["action"],"images")
