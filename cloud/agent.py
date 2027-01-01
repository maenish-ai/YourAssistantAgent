"""Single-owner worker. Bind only to loopback behind an authenticated TLS gateway."""
import hmac
import hashlib
import image_service
import ad_service
import calculator
import content_filter
import planner
import posters
import scene_check
from artifact_store import ArtifactError, ArtifactStore
import json
import os
import re
from job_store import transaction
import ssl
import threading
import subprocess
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DB = os.getenv("AGENT_DB", "jobs.sqlite")
TOKEN = os.getenv("AGENT_TOKEN", "")
wake = threading.Event()


def init():
    with transaction(DB) as db:
        image_service.init_images(db)
        db.execute("CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY, state TEXT, manifest TEXT)")
        db.execute("UPDATE projects SET state='interrupted' WHERE state='running'")
        db.execute("CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, prompt TEXT, result TEXT)")


        if "parent" not in {col[1] for col in db.execute("PRAGMA table_info(jobs)")}:
            db.execute("ALTER TABLE jobs ADD COLUMN parent TEXT")


def context_for(db, parent):
    turns = []
    for _ in range(4):
        if not parent:
            break
        row = db.execute("SELECT prompt,result,parent FROM jobs WHERE id=?", (parent,)).fetchone()
        if not row or row[1] is None:
            raise ValueError("Missing prior turn")
        turns.append(dict(prompt=row[0], result=row[1]))
        parent = row[2]
    return turns[::-1]


def answer(prompt, history=None):
    if not history and prompt.startswith("قائمة "):
        items = [x.strip() for x in re.split("[،,\n]", prompt[6:]) if x.strip()]
        if items:
            return "\n".join("☐ " + x for x in items)
    model = os.getenv("LOCAL_GGUF")
    if not model:
        return "النموذج المحلي غير متصل. جرّب كتابة قائمة خبز، حليب، تفاح"
    # Never pass the owner's bearer token to the inference process.
    env = {key: os.environ[key] for key in ("PATH", "HOME", "LOCAL_GGUF") if key in os.environ}
    proc = subprocess.run(["node", str(Path(__file__).with_name("infer.mjs").resolve())],
                          input=json.dumps(dict(prompt=prompt, history=history or [])).encode(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          env=env, timeout=180, check=True)
    result = json.loads(proc.stdout)["response"]
    if not isinstance(result, str) or not result.strip():
        raise ValueError()
    return result[:12000]


def process(only_id=None, *, reuse_history=True):
    with transaction(DB) as db:
        now = image_service.time.time()
        blocked = now < image_service.blocked_until(db)
        local_only = blocked and image_service.long_quota_pause(db,now)
        row = db.execute("""SELECT j.id,j.prompt,j.parent FROM jobs j LEFT JOIN images i ON i.id=j.id
                            WHERE j.result IS NULL AND (? IS NULL OR j.id=?) AND (i.state IS NULL OR j.parent IS NOT NULL
                            OR i.state IN ('interrupted','packaging','offline') OR ? OR
                            (? AND i.state='queued' AND (instr(j.prompt,char(10))>0 OR instr(j.prompt,?)>0)))
                            ORDER BY j.rowid LIMIT 1""", (only_id,only_id,not blocked,local_only and reuse_history,posters.MARKER)).fetchone()
        if not row:
            return False
        project = db.execute("SELECT state FROM projects WHERE id=?", (row[0],)).fetchone()
        if project:
            manifest = None
            if project[0] == "running":
                return False
            result = "توقّف إنشاء المشروع. أعد إرسال الطلب."
            if project[0] == "queued":
                if not db.execute("UPDATE projects SET state='running' WHERE id=? AND state='queued'", (row[0],)).rowcount:
                    return False
                db.commit()
                try:
                    manifest = json.dumps(calculator.generate(DB, row[0], row[1]))
                    result = "مشروع الحاسبة جاهز. نجحت أربع حالات حسابية معزولة. فك الضغط وافتح index.html."
                except ImportError:
                    result = "ثبّت Wasmtime على خادم المالك لتوليد الحاسبات."
                except (SyntaxError, ValueError, ArithmeticError):
                    result = "راجع الصيغة واستخدم المتغيرين x و y. مثال: حاسبة الخصم | السعر | النسبة | x*(1-y/100)"
                except Exception:
                    result = "تعذّر بناء المشروع أو اختباره أو حفظه على الخادم."
            db.execute("UPDATE projects SET state=?,manifest=? WHERE id=?", ("ready" if manifest else "failed",manifest,row[0]))
            db.execute("UPDATE jobs SET result=? WHERE id=?", (result,row[0]))
            return True
        image = db.execute("SELECT state FROM images WHERE id=?", (row[0],)).fetchone()
        if image:
            manifest = None
            recovery = None
            reason = "interrupted"
            if image[0] in ("queued","waiting","packaging","offline"):
                with transaction(DB) as claim:
                    if not claim.execute("UPDATE images SET state='running' WHERE id=? AND state=?", (row[0],image[0])).rowcount:
                        return False
                try:
                    if row[2]:
                        source = db.execute("SELECT manifest FROM images WHERE id=?", (row[2],)).fetchone()
                        manifest = json.dumps(ad_service.render(DB, row[0], row[2], json.loads(source[0]), row[1]))
                    else:
                        reason = "storage"
                        visual, separator, lines = row[1].partition("\n")
                        visual, poster_lines = posters.split(visual)
                        if image[0] == "offline":
                            local_only = False
                            delivery, reason = None, "offline"
                        elif image[0] == "packaging":
                            local_only = False
                            delivery, reason = image_service.generate(DB,row[0],visual,campaign=bool(separator or poster_lines),packaging=True)
                        elif local_only:
                            delivery, reason = None, "quota_pause"
                        else:
                            delivery, reason = image_service.generate(DB,row[0],visual,campaign=bool(separator or poster_lines))
                        if reuse_history and (separator or poster_lines) and not delivery and reason != "waiting":
                            delivery = image_service.recover_campaign(DB,row[0],visual,reason)
                            if delivery:
                                recovery = delivery["recovery"]
                        if reason == "waiting":
                            return True  # Already committed by generate with the attempt.
                        if local_only and not delivery:
                            # No matching history. Resume normal generation only after the limit expires.
                            db.execute("UPDATE images SET state='waiting' WHERE id=?", (row[0],))
                            return True
                        if delivery:
                            manifest = json.dumps(delivery)
                            if poster_lines:
                                reason = "posters_failed"
                                output = posters.render(ArtifactStore(DB+".files"),row[0],delivery,poster_lines,image_service.bundle)
                                manifest = json.dumps(output)
                                reason = "posters_ready"
                            elif separator:
                                reason = "images_only"
                                designs = None
                                combined = lines.startswith(planner.COMBINED)
                                if combined:
                                    lines = lines.removeprefix(planner.COMBINED)
                                    reason = "combined_failed"
                                    # The video uses the verified originals, independent of poster layout.
                                    try:
                                        designs = posters.render(ArtifactStore(DB+".files"),row[0],delivery,
                                                                 ad_service.captions(lines),image_service.bundle)
                                    except (ValueError, OSError, subprocess.SubprocessError):
                                        designs = None
                                    if designs:
                                        manifest = json.dumps(designs)
                                        reason = "designs_only"
                                video = ad_service.render(DB,row[0],row[0],delivery,lines)
                                video["scene_subject"] = scene_check.subject(visual)
                                video["source_sha256"] = delivery["archive_sha256"]
                                if designs:
                                    video.update(designs=designs["artifacts"], original_sha256=delivery["archive_sha256"],
                                                 source_sha256=designs["archive_sha256"])
                                if recovery:
                                    video["recovery"] = recovery
                                manifest = json.dumps(video)
                                reason = "campaign_ready"
                                if combined:
                                    reason = "combined_ready" if designs else "video_originals"
                except (ValueError, OSError, subprocess.SubprocessError, KeyError, IndexError, TypeError):
                    pass
            elif image[0] == "running":
                return False
            state = "ready" if manifest else "failed"
            result = "تم تجهيز ثلاث صور من Pollinations Classic" if manifest else image_service.failure_message(reason)
            if reason == "offline" and not manifest:
                result = "لم نجد ثلاث صور محلية مطابقة اجتازت الفحص. لم نرسل طلباً خارجياً."
            if reason == "images_only":
                result = "اكتملت الصور وتعذّر تركيب الإعلان. احفظ الصور أو أعد تركيب الإعلان من السجل."
            if reason == "posters_failed":
                result = "اكتملت الصور وتعذّر وضع النص العربي. المرفق يحوي الصور الأصلية فقط."
            if reason == "posters_ready":
                result = "جهزنا ثلاثة تصاميم إعلانية بالنص العربي داخل ملف ZIP."
            if reason == "combined_failed":
                result = "تعذر تجهيز التصاميم والفيديو. المتاح الصور الأصلية فقط."
            if reason == "video_originals":
                result = "جهزنا فيديو MP4 مدته ٣٠ ثانية. تعذر تنسيق التصاميم، فملف ZIP يحتوي الصور الأصلية دون نص."
            if reason == "designs_only":
                result = "جهزنا التصاميم الثلاثة ZIP وتعذر تركيب الفيديو."
            if reason == "combined_ready":
                result = "جاهز للحفظ • ثلاثة تصاميم عربية ZIP وفيديو إعلاني MP4 مدته ٣٠ ثانية."
            if reason == "campaign_ready":
                result = "إعلانك جاهز • ٣٠ ثانية من ثلاث صور مع نص عربي ومؤثر صوتي."
            if recovery and manifest:
                if recovery["reason"] == "offline":
                    result += " استخدمنا صوراً سابقة من سجلّك دون اتصال بالمزوّد."
                elif recovery["reason"] == "quota_pause":
                    result += " استخدمنا ثلاث صور سابقة من سجلّك أثناء انتظار الحصة، دون إرسال طلب خارجي."
                else:
                    result += " تعذّر التوليد، فاستخدمنا ثلاث صور سابقة مطابقة من سجلّك."
            if row[2]:
                result = "إعلانك جاهز • ٣٠ ثانية" if manifest else "تعذّر تجهيز الإعلان. تحقق من الصور وFFmpeg والخط العربي على الخادم."
            db.execute("UPDATE images SET state=?,manifest=? WHERE id=?", (state,manifest,row[0]))
            db.execute("UPDATE jobs SET result=? WHERE id=?", (result,row[0]))
            return True
        try:
            result = answer(row[1], context_for(db, row[2]))
        except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
            result = "تعذّر الاتصال بالنموذج المحلي. أعد المحاولة لاحقاً."
        db.execute("UPDATE jobs SET result=? WHERE id=?", (result, row[0]))
        return True


def worker():
    while True:
        wake.clear()
        if not process():
            wake.wait(5)


def recent_history(db, key):
    """Return up to nine preceding jobs in chronological order within the client budget."""
    rows = db.execute("""SELECT j.prompt,j.result,j.id,COALESCE(i.manifest,p.manifest)
                         FROM jobs j
                         LEFT JOIN images i ON i.id=j.id AND i.state='ready'
                         LEFT JOIN projects p ON p.id=j.id AND p.state='ready'
                         WHERE j.rowid < (SELECT rowid FROM jobs WHERE id=?)
                         ORDER BY j.rowid DESC LIMIT 9""", (key,))
    history = []
    remaining = 48000
    for prompt, result, identifier, manifest in rows:
        entry = dict(prompt=prompt, result=result, id=identifier)
        if manifest and result is not None:
            delivery = json.loads(manifest)
            for field in ("archive_sha256", "video_sha256", "project_sha256", "source_sha256"):
                if re.fullmatch("[a-f0-9]{64}", delivery.get(field, "")):
                    entry.setdefault("delivery", {})[field] = delivery[field]
        size = len(json.dumps(entry, ensure_ascii=False).encode()) + 2
        if size > remaining:
            break
        history.append(entry)
        remaining -= size
    return history[::-1]


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(10)
        super().setup()

    def log_message(self, *args):
        pass

    def authorized(self):
        token = getattr(self.server, "token", TOKEN)
        return bool(token) and hmac.compare_digest(self.headers.get("Authorization", "").encode(),
                                                   ("Bearer " + token).encode())

    def job_created(self, key):
        """Optional session notification after a new job commits."""

    def artifact_sent(self, name, data):
        """Optional local session notification after a complete write."""

    def handle_job(self, *, buffered_body=None):
        self.connection.settimeout(10)
        if not self.authorized():
            return self.send_error(401)
        download = re.fullmatch(r"/artifacts/([a-f0-9-]{36})/([a-f0-9]{64}[.]png|images[.]zip|project[.]zip|ad[.]mp4)", self.path)
        if download and self.command == "GET":
            with transaction(DB) as db:
                table = "projects" if download[2] == "project.zip" else "images"
                record = db.execute(f"SELECT manifest FROM {table} WHERE id=? AND state='ready'", (download[1],)).fetchone()
            if not record:
                return self.send_error(404)
            try:
                store = ArtifactStore(DB+".files")
                manifest = json.loads(record[0])
                if table == "images":
                    content_filter.verify_source(store, download[1], manifest)
                archive = download[2] == "images.zip"
                if download[2] == "project.zip":
                    data = store.read(download[1],manifest["project_sha256"]+".zip")
                elif download[2] == "ad.mp4" and manifest.get("video_sha256"):
                    data = store.read(download[1],manifest["video_sha256"]+".mp4")
                elif archive:
                    records = manifest.get("artifacts", [])
                    expected = manifest.get("archive_sha256")
                    if manifest.get("video_sha256"):
                        # Only automatic campaigns retain screened originals under this job.
                        if not manifest.get("scene_subject") or manifest.get("screened") != content_filter.POLICY:
                            return self.send_error(404)
                        if "designs" in manifest:
                            records = manifest["designs"]
                        else:
                            with transaction(DB) as db:
                                records = [{"name": row[0]} for row in db.execute(
                                    "SELECT name FROM image_parts WHERE id=? ORDER BY idx", (download[1],))]
                        if len(records) != 3 or len({r["name"] for r in records}) != 3 or any(
                                not re.fullmatch(r"[a-f0-9]{64}[.]png", r["name"]) for r in records):
                            return self.send_error(404)
                        expected = manifest.get("source_sha256")
                        if expected is None:  # Older screened campaigns lack a ZIP digest.
                            for item in records:
                                content_filter.check(store.read(download[1],item["name"]))
                    elif not expected or len(records) != 3:
                        return self.send_error(404)
                    data = image_service.bundle(store,download[1],records)
                    if expected is not None and hashlib.sha256(data).hexdigest() != expected:
                        return self.send_error(404)
                elif any(a["name"] == download[2] for a in manifest["artifacts"]):
                    data = store.read(download[1],download[2])
                else:
                    return self.send_error(404)
            except (content_filter.Unavailable,content_filter.Rejected):
                return self.send_error(403)
            except (ArtifactError,OSError):
                return self.send_error(404)
            self.send_response(200)
            self.send_header("Content-Type","application/zip" if download[2].endswith(".zip") else "video/mp4" if download[2]=="ad.mp4" else "image/png")
            self.send_header("Content-Disposition","attachment; filename="+download[2])
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Content-Length",str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            self.artifact_sent(download[2], data)
            return
        project = self.command == "PUT" and re.fullmatch("/projects/([a-f0-9-]{36})", self.path)
        images = self.command == "PUT" and re.fullmatch("/images/([a-f0-9-]{36})", self.path)
        campaign = self.command == "PUT" and re.fullmatch("/campaigns/([a-f0-9-]{36})", self.path)
        images = images or campaign
        if images and self.headers.get("X-Public-Consent") != image_service.CONSENT:
            return self.send_error(403)
        latest = self.command == "GET" and self.path == "/jobs/latest"
        follow = self.command == "PUT" and re.fullmatch("/follow/([a-f0-9-]{36})/([a-f0-9-]{36})", self.path)
        ad = self.command == "PUT" and re.fullmatch("/ads/([a-f0-9-]{36})/([a-f0-9-]{36})", self.path)
        parent = ad[2] if ad else follow[2] if follow else None
        if ad:
            images = ad
        if not project and not images and not latest and not follow and not re.fullmatch("/jobs/[a-f0-9-]{36}", self.path):
            return self.send_error(404)
        key = project[1] if project else images[1] if images else follow[1] if follow else self.path[6:]
        with transaction(DB) as db:
            if self.command == "PUT":
                size = self.headers.get("Content-Length", "")
                if not re.fullmatch("[0-9]{1,5}", size) or not 0 < int(size) <= 8192:
                    return self.send_error(413)
                raw = self.rfile.read(int(size)) if buffered_body is None else buffered_body
                try:
                    prompt = raw.decode().strip()
                except UnicodeError:
                    return self.send_error(400)
                if not prompt or len(raw) != int(size):
                    return self.send_error(400)
                if parent and (parent == key or not db.execute(
                        "SELECT 1 FROM jobs WHERE id=? AND result IS NOT NULL", (parent,)).fetchone()):
                    return self.send_error(409)
                if not (images or project or parent) and self.headers.get("X-Plan")=="arabic-v1":
                    proposal = planner.propose(prompt)
                    if proposal and not db.execute("SELECT 1 FROM jobs WHERE id=?", (key,)).fetchone():
                        action,spec = proposal
                        return self.send_payload(dict(prompt=prompt,result=spec,action=action),200)
                if campaign:
                    visual, _, lines = prompt.partition("\n")
                    if not visual.strip() or not visual.isprintable() or len(raw)>1200 or visual in {".",".."}:
                        return self.send_error(400)
                    try:
                        planner.campaign_lines(visual, lines.removeprefix(planner.COMBINED))
                    except ValueError:
                        return self.send_error(400)
                elif images and (len(raw)>1200 or prompt in {".",".."} or not prompt.isprintable()):
                    return self.send_error(400)
                elif images and not ad and posters.MARKER in prompt:
                    try:
                        if not posters.split(prompt)[1]:
                            return self.send_error(400)
                    except ValueError:
                        return self.send_error(400)
                if ad:
                    try:
                        ad_service.captions(prompt)
                    except ValueError:
                        return self.send_error(400)
                    if not db.execute("SELECT 1 FROM images JOIN jobs USING(id) WHERE id=? AND state='ready' AND parent IS NULL AND manifest NOT LIKE '%video_sha256%'", (parent,)).fetchone():
                        return self.send_error(409)
                inserted = db.execute("INSERT OR IGNORE INTO jobs(id,prompt,parent) VALUES(?,?,?)", (key, prompt, parent))
                if project and inserted.rowcount:
                    db.execute("INSERT INTO projects VALUES(?, 'queued', NULL)", (key,))
                if images and inserted.rowcount:
                    db.execute("INSERT INTO images VALUES(?, 'queued', NULL)", (key,))
            if latest:
                row = db.execute("SELECT prompt,result,id,parent FROM jobs ORDER BY rowid DESC LIMIT 1").fetchone()
            else:
                row = db.execute("SELECT prompt,result,id,parent FROM jobs WHERE id=?", (key,)).fetchone()
            if not row:
                return self.send_error(404)
            if self.command == "PUT" and (row[0] != prompt or row[3] != parent):
                return self.send_error(409)
            media = db.execute("SELECT state,manifest FROM images WHERE id=?", (row[2],)).fetchone()
            calc = db.execute("SELECT state,manifest FROM projects WHERE id=?", (row[2],)).fetchone()
            if self.command == "PUT" and (bool(media) != bool(images) or bool(calc) != bool(project)):
                return self.send_error(409)
            payload = dict(prompt=row[0], result=row[1])
            if calc:
                payload["project_state"] = calc[0]
                if calc[1]:
                    payload["delivery"] = json.loads(calc[1])
            if media:
                payload["image_state"] = media[0]
                if not row[3] and row[1] is None:
                    stats = image_service.progress(db,row[2])
                    payload["image_progress"] = stats
                    payload["progress_text"] = f"تم التحقق من {stats['completed']} من 3 صور"
                    if media[0]=="running":
                        payload["progress_text"] += " • جارٍ التنفيذ"
                    elif stats["retry_after"]:
                        last = db.execute("SELECT outcome FROM image_attempts WHERE id=? ORDER BY started DESC LIMIT 1",
                                          (row[2],)).fetchone()
                        if last and last[0] in ("http_429", "classic_quota_402"):
                            payload["progress_text"] += " • مهلة حدّ الطلبات"
                        elif last and last[0] in ("duplicate", "scene_mismatch"):
                            payload["progress_text"] += " • ننتظر صورة بديلة لأن السابقة مكررة أو غير مطابقة"
                        payload["progress_text"] += f" • الانتظار {stats['retry_after']} ثانية على الأقل"
                if media[1]:
                    payload["delivery"] = json.loads(media[1])
            if latest:
                payload["id"] = row[2]
            if self.headers.get("X-Recent-Jobs") == "1":
                payload["history"] = recent_history(db, row[2])
        if self.command == "PUT" and inserted.rowcount:
            self.job_created(key)
        if row[1] is None:
            wake.set()
        self.send_payload(payload,202 if row[1] is None else 200)

    def send_payload(self, payload, status):
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_GET = do_PUT = handle_job


def create_server(port=8787):
    cert, key = os.getenv("AGENT_CERT"), os.getenv("AGENT_KEY")
    context = None
    if cert is not None or key is not None:
        if not cert or not key:
            raise ValueError("Both AGENT_CERT and AGENT_KEY are required")
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(cert, key)
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    if context:
        server.socket = context.wrap_socket(server.socket, server_side=True,
                                            do_handshake_on_connect=False)
    return server


if __name__ == "__main__":
    if not re.fullmatch("[A-Za-z0-9_-]{32,128}", TOKEN):
        raise SystemExit("Set a random AGENT_TOKEN of 32–128 URL-safe characters")
    os.umask(0o077)
    init()
    server = create_server()
    threading.Thread(target=worker, daemon=True).start()
    server.serve_forever()
