"""Temporary read-only HTTPS delivery of one completed on-demand job."""
import argparse
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import json
import os
import owner_runtime
import pairing_window
from pathlib import Path
import secrets
from job_store import transaction
import ssl
import sys
import subprocess
import tempfile
import time
import uuid

import content_filter


def recover_output(database, key, manifest, field):
    """Recreate only a missing export in memory from this job's verified store."""
    from artifact_store import ArtifactStore
    from image_service import bundle

    directory = database.with_name(database.name + ".files")
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("Missing private store")
    store = ArtifactStore(directory)
    if field in ("project_sha256", "video_sha256"):
        extension = ".zip" if field == "project_sha256" else ".mp4"
        return store.read(key, manifest[field] + extension)
    if field == "source_sha256" and "designs" in manifest:
        records = manifest["designs"]
    elif field == "source_sha256":
        with transaction(database.as_uri() + "?mode=ro", uri=True) as db:
            parts = db.execute("SELECT idx,name FROM image_parts WHERE id=? ORDER BY idx", (key,)).fetchall()
        if [idx for idx, _ in parts] != [0, 1, 2]:
            raise ValueError("Incomplete video sources")
        records = [{"name": name} for _, name in parts]
    else:
        records = manifest.get("artifacts", [])
    if (len(records) != 3 or len({item["name"] for item in records}) != 3
            or not all(item["name"].endswith(".png") for item in records)):
        raise ValueError("Incomplete image set")
    return bundle(store, key, records)


def snapshot(root, key, *, recover=False):
    if str(uuid.UUID(key)) != key:
        raise ValueError("Use the job UUID from the result directory")
    database = root / "jobs.sqlite"
    folder = root / key
    if root.is_symlink() or folder.is_symlink() or database.is_symlink():
        raise ValueError("Unexpected symbolic link")
    with transaction(database.as_uri() + "?mode=ro", uri=True) as db:
        row = db.execute("""SELECT i.manifest,p.manifest FROM jobs j
            LEFT JOIN images i ON i.id=j.id AND i.state='ready'
            LEFT JOIN projects p ON p.id=j.id AND p.state='ready'
            WHERE j.id=? AND j.result IS NOT NULL""", (key,)).fetchone()
    if not row or bool(row[0]) == bool(row[1]):
        raise ValueError("No completed delivery")
    manifest = json.loads(row[0] or row[1])
    if row[1]:
        items = {"project.zip": "project_sha256"}
    else:
        if manifest.get("screened") != content_filter.POLICY:
            raise ValueError("Media screening required")
        items = ({"ad.mp4": "video_sha256", "images.zip": "source_sha256"}
                 if "video_sha256" in manifest else {"images.zip": "archive_sha256"})
    files, digests = {}, {}
    for name, field in items.items():
        path = folder / name
        if path.is_symlink():
            raise ValueError("Unsafe output")
        if recover and not path.exists():
            data = recover_output(database, key, manifest, field)
        else:
            if not path.is_file():
                raise ValueError("Missing output")
            with path.open("rb") as source:
                data = source.read(4194305)
        digest = hashlib.sha256(data).hexdigest()
        if not 0 < len(data) <= 4194304 or digest != manifest.get(field):
            raise ValueError("Invalid output size or digest")
        digests[field] = digest
        files["/artifacts/" + key + "/" + name] = data
    payload = dict(id=key, prompt="استلام خاص", result="احفظ المرفق قبل انتهاء الجلسة. الاستلام للقراءة فقط.",
                   delivery=digests, history=[])
    payload["project_state" if row[1] else "image_state"] = "ready"
    return payload, files


class Receiver(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(10)
        super().setup()

    def log_message(self, *args):
        pass

    def do_PUT(self):
        self.send_error(405)

    def do_GET(self):
        server = self.server
        if time.monotonic() >= server.deadline:
            return self.send_error(410)
        if not hmac.compare_digest(self.headers.get("Authorization", "").encode(),
                                   ("Bearer " + server.token).encode()):
            return self.send_error(401)
        if self.path in ("/jobs/latest", "/jobs/" + server.payload["id"]):
            body = json.dumps(server.payload, ensure_ascii=False).encode()
            mime = "application/json; charset=utf-8"
        elif self.path in server.files:
            body = server.files[self.path]
            mime = "video/mp4" if self.path.endswith(".mp4") else "application/zip"
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)


def tls_server(address, port, cert, private_key, handler):
    ip = ipaddress.IPv4Address(address)
    if not (ip.is_loopback or any(ip in ipaddress.ip_network(net) for net in
                                  ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))):
        raise ValueError("Only a local or LAN address is supported")
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    pin = None
    if cert is None and private_key is None:
        with tempfile.TemporaryDirectory() as temp:
            leaf = Path(temp) / "session.crt"
            keyfile = Path(temp) / "session.key"
            subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                            "-days", "1", "-sha256", "-subj", "/CN=" + str(ip),
                            "-addext", "subjectAltName=IP:" + str(ip),
                            "-addext", "basicConstraints=critical,CA:FALSE",
                            "-addext", "extendedKeyUsage=serverAuth",
                            "-keyout", str(keyfile), "-out", str(leaf)],
                           check=True, timeout=30, stderr=subprocess.DEVNULL)
            context.load_cert_chain(leaf, keyfile)
            pin = hashlib.sha256(ssl.PEM_cert_to_DER_cert(leaf.read_text())).hexdigest()
    elif not cert or not private_key:
        raise ValueError("Both AGENT_CERT and AGENT_KEY are required")
    else:
        context.load_cert_chain(cert, private_key)
    server = ThreadingHTTPServer((address, port), handler)
    try:
        server.socket = context.wrap_socket(server.socket, server_side=True,
                                            do_handshake_on_connect=False)
        server.token = secrets.token_urlsafe(32)
        server.pairing = "m1." + pin + "." + server.token if pin else server.token
        server.deadline = time.monotonic() + 600
        server.timeout = 1
        return server
    except Exception:
        server.server_close()
        raise


def create(address, port, cert, private_key, delivery):
    server = tls_server(address, port, cert, private_key, Receiver)
    server.payload, server.files = delivery
    return server


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("job")
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument("--qr", action="store_true", help="Show the key privately on the desktop for 90 seconds")
    parser.add_argument("--recover", action="store_true", help="Serve missing exports from verified private copies")
    args = parser.parse_args()
    root = owner_runtime.directory()
    if not sys.stdout.isatty():
        raise SystemExit("استخدم طرفية تفاعلية خاصة بالمالك")
    try:
        delivery = snapshot(root, args.job, recover=args.recover)
    except (ValueError, OSError, KeyError, TypeError) as error:
        if str(error) == "Missing output":
            raise SystemExit("ملف التسليم مفقود. جرّب وضع recover على Windows أو --recover على Linux.") from None
        raise SystemExit("تعذر التحقق من ملفات المهمة. لم تُفتح جلسة مشاركة.") from None
    with create(args.bind, 8787, os.getenv("AGENT_CERT"), os.getenv("AGENT_KEY"), delivery) as server:
        print("https://" + args.bind + ":8787", *[p.split("/")[-1] for p in server.files])
        print("مفتاح خاص لعشر دقائق فقط، لا تشاركه في المحادثة")
        print("اضغط تحديث سجل الجهازين ثم احفظ المرفق. للإغلاق المبكر اضغط Ctrl+C")
        pairing_window.serve(server, args.qr)


if __name__ == "__main__":
    main()
