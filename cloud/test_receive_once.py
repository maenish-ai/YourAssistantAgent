import hashlib
import http.client
import json
from pathlib import Path
from job_store import transaction
import ssl
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch

import agent
import content_filter
import receive_once
import image_service
from artifact_store import ArtifactStore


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
        with transaction(self.root / "jobs.sqlite") as db:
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

    def test_recover_video_and_sources_only_when_missing(self):
        store = ArtifactStore(self.root / "jobs.sqlite.files")
        records = [store.save(self.key, "test.png", bytes([i]), "image") for i in range(3)]
        archive = image_service.bundle(store, self.key, records)
        video = store.save(self.key, "test.mp4", b"verified video", "video")
        manifest = dict(screened=content_filter.POLICY, video_sha256=video["sha256"],
                        source_sha256=hashlib.sha256(archive).hexdigest())
        with transaction(self.root / "jobs.sqlite") as db:
            db.execute("UPDATE images SET manifest=?", (json.dumps(manifest),))
            db.executemany("INSERT INTO image_parts VALUES(?,?,?)",
                           [(self.key,i,r["name"]) for i,r in enumerate(records)])
        folder = self.root / self.key
        with self.assertRaises(ValueError):
            receive_once.snapshot(self.root, self.key, recover=True)
        folder.rename(self.root / "interrupted")
        with self.assertRaises(ValueError):
            receive_once.snapshot(self.root, self.key)
        with patch.object(image_service, "fetch", side_effect=AssertionError):
            payload, files = receive_once.snapshot(self.root, self.key, recover=True)
        self.assertEqual(set(files.values()), {archive, b"verified video"})
        self.assertNotIn("private", json.dumps(payload))
        self.assertFalse(folder.exists())
        with transaction(self.root / "jobs.sqlite") as db:
            db.execute("DELETE FROM image_parts WHERE idx=1")
        with self.assertRaises(ValueError):
            receive_once.snapshot(self.root, self.key, recover=True)
        manifest = dict(screened=content_filter.POLICY, artifacts=records,
                        archive_sha256=hashlib.sha256(archive).hexdigest())
        with transaction(self.root / "jobs.sqlite") as db:
            db.execute("UPDATE images SET manifest=?", (json.dumps(manifest),))
        self.assertEqual(list(receive_once.snapshot(self.root, self.key, recover=True)[1].values()), [archive])

    def test_recover_project_rechecks_private_digest(self):
        store = ArtifactStore(self.root / "jobs.sqlite.files")
        record = store.save(self.key, "project.zip", b"project bytes", "project")
        with transaction(self.root / "jobs.sqlite") as db:
            db.execute("DELETE FROM images")
            db.execute("INSERT INTO projects VALUES(?, 'ready', ?)",
                       (self.key, json.dumps(dict(project_sha256=record["sha256"]))))
        _, files = receive_once.snapshot(self.root, self.key, recover=True)
        self.assertEqual(list(files.values()), [b"project bytes"])
        (store.root / self.key / record["name"]).write_bytes(b"changed")
        with self.assertRaises(ValueError):
            receive_once.snapshot(self.root, self.key, recover=True)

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

    def test_automatic_certificate_is_unique_and_bound_to_ip(self):
        pins = set()
        for _ in range(2):
            with receive_once.create("127.0.0.1", 0, None, None, receive_once.snapshot(self.root, self.key)) as server:
                threading.Thread(target=server.serve_forever, daemon=True).start()
                try:
                    version, pin, token = server.pairing.split(".")
                    self.assertEqual(version, "m1")
                    self.assertEqual(token, server.token)
                    # Finish an anonymous HTTP exchange instead of disconnecting
                    # immediately after the certificate handshake.
                    probe = http.client.HTTPSConnection(*server.server_address,
                        context=ssl._create_unverified_context(), timeout=5)
                    try:
                        probe.connect()
                        pem = ssl.DER_cert_to_PEM_cert(probe.sock.getpeercert(True))
                        probe.request("GET", "/jobs/latest")
                        denied = probe.getresponse()
                        self.assertEqual(denied.status, 401)
                        denied.read()
                    finally:
                        probe.close()
                    self.assertEqual(hashlib.sha256(ssl.PEM_cert_to_DER_cert(pem)).hexdigest(), pin)
                    context = ssl.create_default_context(cadata=pem)
                    client = http.client.HTTPSConnection(*server.server_address, context=context, timeout=5)
                    client.request("GET", "/jobs/latest", headers={"Authorization":"Bearer "+token})
                    response = client.getresponse()
                    self.assertEqual(response.status, 200)
                    response.read()
                    client.close()
                    pins.add(pin)
                finally:
                    server.shutdown()
        self.assertEqual(len(pins), 2)
        with self.assertRaises(ValueError):
            receive_once.create("127.0.0.1", 0, "incomplete", None, ({}, {}))
