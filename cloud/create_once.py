"""One approved job per owner-run HTTPS session, sharing the local quota ledger."""
import argparse
import hashlib
import json
import math
import os
import owner_runtime
from pathlib import Path
import re
import sqlite3
import sys
import threading
import time
import uuid

import agent
import image_service
import on_demand
import planner
from receive_once import tls_server


class SessionHandler(agent.Handler):
    def check_access(self):
        if time.monotonic() >= self.server.deadline:
            self.send_error(410)
            return False
        if not self.authorized():
            self.send_error(401)
            return False
        del self.headers["X-Recent-Jobs"]
        return True

    def do_GET(self):
        if not self.check_access():
            return
        key = self.server.job
        if not key:
            return self.send_error(404)
        if self.path == "/jobs/latest":
            self.path = "/jobs/" + key
        if self.path != "/jobs/" + key and not self.path.startswith("/artifacts/" + key + "/"):
            return self.send_error(404)
        self.handle_job()

    def artifact_sent(self, name, data):
        if name not in ("images.zip", "project.zip", "ad.mp4"):
            return
        with self.server.admission:
            origin = self.server.origin
        if origin is None:
            return
        recipient = ("نفس عنوان الطلب" if self.client_address[0] == origin
                     else "عنوان شبكة مختلف عن عنوان الطلب")
        try:
            self.server.notify(f"أرسل المحرك {name} إلى {recipient} • SHA-256 {hashlib.sha256(data).hexdigest()}")
        except (OSError, ValueError):
            pass  # A closed console cannot invalidate an already written download.

    def send_payload(self, payload, status):
        if self.command == "GET":
            payload["id"] = self.server.job
        super().send_payload(payload, status)

    def do_PUT(self):
        if not self.check_access():
            return
        route = re.fullmatch(r"/(jobs|projects|images|campaigns)/([a-f0-9-]{36})", self.path)
        if not route:
            return self.send_error(405)
        kind, key = route.groups()
        try:
            if str(uuid.UUID(key)) != key:
                raise ValueError()
        except ValueError:
            return self.send_error(400)
        size = self.headers.get("Content-Length", "")
        if not re.fullmatch("[0-9]{1,5}", size) or not 0 < int(size) <= 8192:
            return self.send_error(413)
        raw = self.rfile.read(int(size))
        if len(raw) != int(size):
            return self.send_error(400)
        if not self.check_access():
            return
        if kind == "jobs":
            try:
                text = raw.decode().strip()
                plan = planner.propose(text)
            except ValueError:
                return self.send_error(400)
            action, spec = plan or ("clarify", "اختر ثلاث صور أو إعلان فيديو أو حاسبة.")
            if action in ("images", "campaign") and self.server.job is None:
                with sqlite3.connect(agent.DB) as db:
                    delay = image_service.blocked_until(db) - time.time()
                if delay > 0 and delay >= self.server.deadline - time.monotonic():
                    action = "clarify"
                    spec = (f"لن يحين دور الصور قبل انتهاء الجلسة. انتظر {math.ceil(delay)} ثانية على الأقل "
                            "ثم افتح جلسة جديدة. لم نرسل الوصف ويمكنك طلب مشروع محلي الآن.")
            return self.send_payload(dict(prompt=text, result=spec, action=action), 200)

        # Authenticate and buffer before taking the admission lock. A duplicate
        # PUT can recover the current job but must never select an older job.
        with self.server.admission, sqlite3.connect(agent.DB) as db:
            if not self.check_access():
                return
            if self.server.job is not None:
                if self.server.job != key or self.server.kind != kind:
                    return self.send_error(409)
            elif db.execute("SELECT 1 FROM jobs WHERE id=?", (key,)).fetchone():
                return self.send_error(409)
            try:
                self.handle_job(buffered_body=raw)
            finally:
                if self.server.job is None and db.execute("SELECT 1 FROM jobs WHERE id=?", (key,)).fetchone():
                    self.server.kind = kind
                    self.server.origin = self.client_address[0]
                    self.server.job = key
                    self.server.accepted.set()
                    print("معرّف المهمة", key, flush=True)


def create(address, port, cert, private_key):
    server = tls_server(address, port, cert, private_key, SessionHandler)
    server.job = None
    server.origin = None
    server.notify = print
    server.admission = threading.Lock()
    server.accepted = threading.Event()
    return server


def resume(server, key, confirm=input):
    """Only the local owner can bind a fresh pairing key to a pending job."""
    if str(uuid.UUID(key)) != key:
        raise ValueError("Invalid UUID")
    with sqlite3.connect(agent.DB) as db:
        row = db.execute("""SELECT prompt,state FROM jobs JOIN images USING(id)
            WHERE id=? AND result IS NULL AND parent IS NULL
            AND state IN ('waiting','packaging')""", (key,)).fetchone()
    if not row:
        raise ValueError("لا توجد مهمة صور قابلة للاستئناف بهذا المعرّف")
    prompt, state = row
    print(json.dumps(prompt, ensure_ascii=False))
    message = ("إكمال التجهيز محلياً" if state == "packaging" else
               "إرسال الوصف العام مجدداً إلى Pollinations Classic للصور المتبقية ضمن الحصة المجانية")
    if confirm(message + " ومشاركة المهمة في جلسة جديدة؟ اكتب نعم للموافقة ").strip() != "نعم":
        return False
    server.kind = "campaigns" if "\n" in prompt else "images"
    server.job = key
    server.accepted.set()
    return True


def execute(server):
    while time.monotonic() < server.deadline:
        if not server.accepted.wait(0.5):
            continue
        key = server.job
        if not agent.process(only_id=key, reuse_history=False):
            time.sleep(1)
            continue
        with sqlite3.connect(agent.DB) as db:
            row = db.execute("""SELECT j.result,COALESCE(i.manifest,p.manifest)
                FROM jobs j LEFT JOIN images i USING(id) LEFT JOIN projects p USING(id)
                WHERE j.id=?""", (key,)).fetchone()
        if row[0] is not None:
            if row[1]:
                on_demand.export(key, json.loads(row[1]))
            return


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument("--resume", metavar="UUID")
    args = parser.parse_args()
    root = owner_runtime.directory()
    if not sys.stdout.isatty():
        raise SystemExit("استخدم طرفية تفاعلية خاصة بالمالك")
    with owner_runtime.exclusive(root):
        agent.DB = str(root / "jobs.sqlite")
        agent.init()
        with create(args.bind, 8787, os.getenv("AGENT_CERT"), os.getenv("AGENT_KEY")) as server:
            if args.resume:
                try:
                    if not resume(server, args.resume):
                        return
                except ValueError as exc:
                    raise SystemExit(str(exc))
            print("https://" + args.bind + ":8787")
            print("مفتاح إنشاء مهمة واحدة واستلامها لعشر دقائق. احتفظ به على جهازيك فقط")
            print(server.pairing)
            threading.Thread(target=execute, args=(server,), daemon=True).start()
            try:
                while time.monotonic() < server.deadline:
                    server.handle_request()
            except KeyboardInterrupt:
                pass


if __name__ == "__main__":
    main()
