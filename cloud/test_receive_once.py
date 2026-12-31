import hashlib
import http.client
import json
from pathlib import Path
import sqlite3
import ssl
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch

import agent
import content_filter
import receive_once


class PrivateDelivery(unittest.TestCase):
    key = "01234567-89ab-4def-8765-0123456789ab"

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        folder = self.root / self.key
        folder.mkdir()
        with patch.object(agent, "DB", str(self.root / "jobs.sqlite")):
            agent.init()
        manifest = dict(screened=content_filter.POLICY)
        for name, field in (("images.zip", "source_sha256"), ("ad.mp4", "video_sha256")):
            data = name.encode()
            (folder / name).write_bytes(data)
            manifest[field] = hashlib.sha256(data).hexdigest()
        with sqlite3.connect(self.root / "jobs.sqlite") as db:
            db.execute("INSERT INTO jobs VALUES(?, 'private','private',NULL)", (self.key,))
            db.execute("INSERT INTO images VALUES(?, 'ready',?)", (self.key, json.dumps(manifest)))
            db.execute("INSERT INTO jobs VALUES('other','private','private',NULL)")

    def test_snapshot_rejects_corruption_and_links(self):
        path = self.root / self.key / "images.zip"
        path.write_bytes(b"corrupt")
        with self.assertRaises(ValueError):
            receive_once.snapshot(self.root, self.key)
        path.rename(path.with_suffix(".old"))
        path.with_suffix(".old").write_bytes(b"images.zip")
        path.symlink_to(path.with_suffix(".old"))
        with self.assertRaises(ValueError):
            receive_once.snapshot(self.root, self.key)

    def test_no_wildcard_or_public_address(self):
        for address in ("0.0.0.0", "203.0.113.1", "224.0.0.1"):
            with self.assertRaises(ValueError):
                receive_once.create(address, 0, "", "", None)

    def test_tls_clients(self):
        cert, key = self.root / "test.crt", self.root / "test.key"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                        "-subj", "/CN=localhost", "-addext", "subjectAltName=IP:127.0.0.1",
                        "-days", "1", "-keyout", str(key), "-out", str(cert)],
                       check=True, stderr=subprocess.DEVNULL)
        session = receive_once.snapshot(self.root, self.key)
        server = receive_once.create("127.0.0.1", 0, cert, key, session)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        context = ssl.create_default_context(cafile=str(cert))

        def request(path, code, method="GET", token=None):
            client = http.client.HTTPSConnection(*server.server_address, timeout=5, context=context)
            try:
                client.request(method, path, headers={"X-Recent-Jobs": "1",
                    "Authorization": "Bearer " + (token or server.token)})
                response = client.getresponse()
                self.assertEqual(response.status, code)
                if code == 200:
                    self.assertEqual(response.getheader("Cache-Control"), "no-store")
                return response.read()
            finally:
                client.close()

        job = "/jobs/" + self.key
        base = "/artifacts/" + self.key + "/"
        request("/jobs/latest", 401, token="wrong")
        request(base+"images.zip", 401, token="wrong")
        request(job, 405, "PUT")
        request("/jobs/other", 404)
        request("/artifacts/other/images.zip", 404)
        request(base+"project.zip", 404)
        raw = request("/jobs/latest", 200)
        self.assertNotIn(b"private", raw)
        self.assertEqual(raw, request(job, 200))
        self.assertEqual(json.loads(raw)["history"], [])
        for name in ("images.zip", "ad.mp4"):
            self.assertEqual(request(base+name, 200), name.encode())
        server.deadline = 0
        request(job, 410)
        request(base+"ad.mp4", 410)
