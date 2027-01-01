"""Temporary multi-request HTTPS access to the owner's local engine."""
import argparse
import hashlib
import hmac
import sys
import threading
import time

import agent
import owner_runtime
import pairing_window
from receive_once import tls_server


class OwnerHandler(agent.Handler):
    def authorized(self):
        return time.monotonic() < self.server.deadline and super().authorized()

    def peer_tag(self):
        return hmac.digest(self.server.token.encode(), self.client_address[0].encode(), "sha256")

    def job_created(self, key):
        with self.server.origin_lock:
            origins = self.server.origins
            if len(origins) >= 256:
                origins.pop(next(iter(origins)))
            origins[key] = self.peer_tag()

    def artifact_sent(self, name, data):
        if name not in ("project.zip", "images.zip", "ad.mp4"):
            return
        key = self.path.split("/")[2]
        with self.server.origin_lock:
            origin = self.server.origins.get(key)
        relation = "عنوان الطلب غير معروف في الجلسة"
        if origin is not None:
            relation = "نفس عنوان الطلب" if origin == self.peer_tag() else "عنوان مختلف عن عنوان الطلب"
        try:
            self.server.notify(f"أرسل المحرك {name} • {relation} • SHA-256 {hashlib.sha256(data).hexdigest()}")
        except (OSError, ValueError):
            pass  # A closed console does not invalidate the download.

    def do_PUT(self):
        # Recheck the session after reading the body, before accepting a job.
        if not self.authorized():
            return self.send_error(401)
        size = self.headers.get("Content-Length", "")
        if not size.isascii() or not size.isdecimal() or len(size) > 5 or not 0 < int(size) <= 8192:
            return self.send_error(413)
        body = self.rfile.read(int(size))
        self.handle_job(buffered_body=body)


def create(address, port=8787):
    server = tls_server(address, port, None, None, OwnerHandler)
    server.origins = {}
    server.origin_lock = threading.Lock()
    server.notify = print
    server.daemon_threads = False  # Drain accepted handlers under the worker lock.
    server.deadline = time.monotonic() + 3600
    return server


def work(server):
    while time.monotonic() < server.deadline:
        agent.wake.clear()
        if not agent.process():
            agent.wake.wait(5)


def run(root, address, qr, confirm=input):
    print("جلسة المالك لمدة ساعة. حامل المفتاح يستطيع إرسال طلبات وقراءة السجل والمرفقات السابقة.")
    print("سيستأنف المحرك المهام المعلقة المعتمدة وقد يرسل أوصافها العامة إلى مزوّد الصور.")
    if confirm("للسماح بهذا الوصول على أجهزتك الخاصة اكتب نعم ").strip() != "نعم":
        return
    with owner_runtime.exclusive(root):
        agent.DB = str(root / "jobs.sqlite")
        agent.init()
        worker = None
        try:
            with create(address) as server:
                try:
                    worker = threading.Thread(target=work, args=(server,))
                    print("https://" + address + ":8787")
                    print("استخدم نفس مفتاح المالك على الجهازين فقط. للإغلاق المبكر اضغط Ctrl+C")
                    pairing_window.serve(server, qr, worker.start)
                finally:
                    server.deadline = 0
                    agent.wake.set()
        finally:
            if worker and worker.is_alive():
                print("أغلقنا الاتصال. انتظر حتى تنتهي الخطوة الجارية قبل إغلاق الطرفية.")
                worker.join()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument("--qr", action="store_true")
    args = parser.parse_args()
    if not sys.stdout.isatty() or not sys.stdin.isatty():
        raise SystemExit("استخدم طرفية تفاعلية خاصة بالمالك")
    run(owner_runtime.directory(), args.bind, args.qr)
