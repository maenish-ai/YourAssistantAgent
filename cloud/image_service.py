"""Only public, explicitly approved descriptions. Single worker per egress IP."""
import hashlib
import json
import ad_service
import posters
import content_filter
import scene_check
import http.client
import io
import zipfile
import os
from pathlib import Path
from job_store import transaction
import subprocess
from email.utils import parsedate_to_datetime
import math
from image_artifacts import valid_png
import time
import urllib.error
import urllib.parse
import urllib.request

from artifact_store import ArtifactStore
from provider_router import (CLASSIC, CLASSIC_DOCS, CLASSIC_INTERVAL, VERIFIED_PROVIDERS,
                             ProviderRouter, classic_matches)

CONSENT = "pollinations-public-v1"
MAX_SIZE = 4 * 1024 * 1024


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


_review = None


def review_classic():
    """Single worker. Only fetch public documentation, never the task or pairing key."""
    global _review
    now = time.monotonic()
    if _review and now < _review[0]:
        return _review[1]
    problem = "docs_unavailable"
    try:
        with urllib.request.build_opener(NoRedirect()).open(CLASSIC_DOCS, timeout=10) as response:
            data = response.read(65537)
            if response.status == 200 and len(data) <= 65536:
                problem = None if classic_matches(data.decode("utf-8")) else "docs_changed"
    except (OSError, http.client.HTTPException, UnicodeError):
        pass
    _review = (now + (60 if problem else 600), problem)
    return problem


def fetch(prompt, seed):
    url = "https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt, safe="")
    url += f"?width=512&height=512&seed={seed}&safe=true"
    req = urllib.request.Request(url, headers={
        "User-Agent":"MaenishAssistant/0.1 (https://github.com/maenish-ai/YourAssistantAgent)",
        "Accept":"image/jpeg"})
    with urllib.request.build_opener(NoRedirect()).open(req, timeout=90) as response:
        if response.status != 200 or response.headers.get_content_type() != "image/jpeg":
            raise ValueError("Unexpected response")
        data = response.read(MAX_SIZE + 1)
    if len(data)>MAX_SIZE or not data.startswith(b"\xff\xd8") or not data.endswith(b"\xff\xd9"):
        raise ValueError("Invalid JPEG")
    return data


def decode(data):
    return subprocess.run(["java","-Xmx64m","-Djava.awt.headless=true",
                           str(Path(__file__).with_name("DecodeImage.java").resolve())],
                          input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          env={"PATH":os.environ["PATH"]}, check=True, timeout=25).stdout


def preflight(campaign):
    """Never spend a free slot to find out that local decoding is broken."""
    try:
        from PIL import Image
        sample = io.BytesIO()
        Image.new("RGB", (512,512), "teal").save(sample, format="JPEG")
        frame = decode(sample.getvalue())
        if not valid_png(frame):
            return "decoder_unavailable"
    except (ImportError, OSError, ValueError, subprocess.SubprocessError):
        return "decoder_unavailable"
    if campaign:
        try:
            ad_service.probe(frame)
        except (OSError, ValueError, subprocess.SubprocessError):
            return "encoder_unavailable"
    return None


def init_images(db):
    db.execute("CREATE TABLE IF NOT EXISTS images(id TEXT PRIMARY KEY, state TEXT, manifest TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS image_attempts(id TEXT, slot INTEGER, started REAL, outcome TEXT, PRIMARY KEY(id,slot))")
    db.execute("CREATE TABLE IF NOT EXISTS image_parts(id TEXT, idx INTEGER, name TEXT, PRIMARY KEY(id,idx))")
    db.execute("CREATE TABLE IF NOT EXISTS image_limits(provider TEXT PRIMARY KEY, until REAL)")
    # A decoded attempt and its part commit together, before the worker
    # commits the job state. Never replay a request with unknown outcome.
    for key, in db.execute("SELECT id FROM images WHERE state='running'").fetchall():
        parts = db.execute("SELECT idx,name FROM image_parts WHERE id=? ORDER BY idx", (key,)).fetchall()
        attempts = db.execute("SELECT slot,outcome FROM image_attempts WHERE id=? ORDER BY rowid", (key,)).fetchall()
        state = "interrupted"
        indexes = list(range(len(parts)))
        if (1 <= len(parts) <= 3 and [idx for idx, _ in parts] == indexes
                and len({name for _, name in parts}) == len(parts)
                and attempts and attempts[-1][1] == "decoded"
                and all(outcome != "started" for _, outcome in attempts)
                and [slot % 3 for slot, outcome in attempts if outcome == "decoded"] == indexes):
            state = "packaging" if len(parts) == 3 else "waiting"
        db.execute("UPDATE images SET state=? WHERE id=? AND state='running'", (state,key))


def bundle(store, key, records):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for i, record in enumerate(records, 1):
            archive.writestr(zipfile.ZipInfo(f"image-{i}.png"), store.read(key, record["name"]))
    return buffer.getvalue()


def blocked_until(db):
    last = db.execute("SELECT MAX(started) FROM image_attempts").fetchone()[0]
    limit = db.execute("SELECT until FROM image_limits WHERE provider=?", (CLASSIC.name,)).fetchone()
    return max(last + CLASSIC_INTERVAL + 1 if last else 0, limit[0] if limit else 0)


def long_quota_pause(db, now):
    limit = db.execute("SELECT until FROM image_limits WHERE provider=?", (CLASSIC.name,)).fetchone()
    if not limit or limit[0] <= now + 120:
        return False
    last = db.execute("SELECT outcome FROM image_attempts ORDER BY started DESC, rowid DESC LIMIT 1").fetchone()
    return bool(last and last[0] in ("http_429", "classic_quota_402"))


def progress(db, key):
    count = db.execute("SELECT COUNT(*) FROM image_parts WHERE id=?", (key,)).fetchone()[0]
    delay = max(0, math.ceil(blocked_until(db) - time.time()))
    return dict(completed=count, total=3, retry_after=delay)


def retry_seconds(header):
    if not header:
        return 0
    try:
        if header.isascii() and header.isdecimal():
            return int(header) if len(header)<=12 else 10**12
        instant = parsedate_to_datetime(header)
        if instant.tzinfo is not None:
            return max(0, math.ceil(instant.timestamp()-time.time()))
    except (ValueError, TypeError, OSError, OverflowError):
        pass
    return None


FAILURES = {
    "docs_unavailable": "تعذّر التحقق من وثائق الخدمة المجانية. لم نرسل الوصف. جرّب لاحقاً.",
    "docs_changed": "لم تتطابق وثائق الخدمة مع شروط التوليد المجاني المعتمدة. توقفنا قبل إرسال الوصف.",
    "decoder_unavailable": "فشل اختبار قراءة الصور قبل الإرسال. تحقق من JDK وDecodeImage.java وPillow على المحرك.",
    "encoder_unavailable": "فشل اختبار تركيب الإعلان قبل الإرسال. تحقق من FFmpeg وFFprobe والخط العربي أو اطلب الصور وحدها.",
    "quota_pause": "لم نتمكّن من التحقق من الصور السابقة أثناء انتظار الحصة. لم نرسل طلباً خارجياً.",
    "scene_unavailable": "تعذّر تشغيل فحص المشهد. تحقق من SCENE_MODEL على الخادم.",
    "scene_unknown": "لا يمكن التحقق من موضوع الإعلان. راجع الخطة مجدداً أو اختر صوراً من السجل.",
    "scene_mismatch": "لم تطابق إحدى الصور الموضوع بثقة كافية. توقف التنفيذ قبل التسليم.",
    "filter_unavailable": "تعذّر فحص المحتوى. تحقق من نموذج CONTENT_MODEL واعتماداته على الخادم.",
    "unsafe": "حُجبت النتيجة لأن فحص المحتوى لم يؤكد سلامتها. لم يُسلّم أي ملف.",
    "interrupted": "توقف الخادم أثناء التنفيذ. لم نكرر طلباً قد يكون وصل إلى الخدمة.",
    "classic_quota_402": "بلغت الخدمة حدّ الطلبات المجانية (402). انتظر قبل إرسال طلب جديد. لم يتم الدفع.",
    "http_402": "طلبت الخدمة الدفع. توقفنا دون دفع.",
    "http_429": "بلغت الخدمة حدّ الطلبات. انتظر قبل إرسال طلب جديد.",
    "http_403": "رفضت الخدمة الوصول. لم نحاول تجاوز الرفض.",
    "http_401": "طلبت الخدمة تسجيل الدخول. لم ننشئ حساباً.",
    "network": "تعذّر الوصول إلى خدمة الصور. تحقق من اتصال الخادم.",
    "timeout": "انتهت مهلة خدمة الصور. جرّب لاحقاً.",
    "decoder": "تعذّر تشغيل قارئ الصور. تحقق من JDK على الخادم.",
    "invalid": "لم تصل صورة يمكن التحقق منها. لم نرسل ملفاً ناقصاً.",
    "duplicate": "أعادت الخدمة صوراً مكررة أو متشابهة جداً. جرّب وصفاً مختلفاً.",
    "storage": "تعذّر حفظ الصور أو التحقق من الملفات المحفوظة.",
    "unavailable": "لا توجد خدمة مجانية معتمدة متاحة لهذا الطلب.",
}


def failure_message(code):
    if code in FAILURES:
        return FAILURES[code]
    if code.startswith("http_") and code[5:].isdigit():
        return f"تعذّر إكمال الصور. ردّت الخدمة بالرمز {code[5:]}. جرّب لاحقاً."
    return "تعذّر إكمال الصور. لم تُسلّم مجموعة ناقصة."


def distinct_preview(preview, previous):
    """Conservative near-duplicate gate on decoded pixels, independent of file encoding."""
    if not isinstance(preview, bytes) or len(preview) != 32*32*3:
        raise content_filter.Unavailable("Missing RGB preview")
    for other in previous:
        # Mean absolute difference over all RGB channels, on an 8-bit scale.
        if sum(abs(a-b) for a,b in zip(preview,other)) <= 4*len(preview):
            return False
    return True


def generate(database, key, prompt, campaign=False, *, packaging=False):
    """One provider request per turn. Only committed waiting states are resumable."""
    if not packaging and CLASSIC not in ProviderRouter(VERIFIED_PROVIDERS).candidates("image"):
        return None, "unavailable"
    try:
        content_filter.session()
    except content_filter.Unavailable:
        return None, "filter_unavailable"
    topic = scene_check.subject(prompt)
    if campaign or topic:
        if not topic:
            return None, "scene_unknown"
        try:
            scene_check.session()
        except scene_check.Unavailable:
            return None, "scene_unavailable"
    store = ArtifactStore(database+".files")
    with transaction(database) as db:
        names = [r[0] for r in db.execute("SELECT name FROM image_parts WHERE id=? ORDER BY idx", (key,))]
        index = len(names)
        attempt = db.execute("SELECT COUNT(*) FROM image_attempts WHERE id=? AND slot%3=?", (key,index)).fetchone()[0]
        if (packaging and index != 3) or (not packaging and (attempt >= 3 or index >= 3)):
            return None, "interrupted"
        previews = []
        for name in names:
            try:
                prior = store.read(key,name)
                if packaging and not valid_png(prior):
                    return None, "invalid"
                preview = content_filter.check(prior)
                if not distinct_preview(preview, previews):
                    return None, "duplicate"
                previews.append(preview)
                if topic:
                    scene_check.check(prior,topic)
            except scene_check.Mismatch:
                return None, "scene_mismatch"
            except scene_check.Unavailable:
                return None, "scene_unavailable"
            except content_filter.Unavailable:
                return None, "filter_unavailable"
            except content_filter.Rejected:
                return None, "unsafe"
        if packaging:
            return finish_delivery(store, key, names, topic)
        problem = preflight(campaign) or review_classic()
        if problem:
            return None, problem
        quota_seen = db.execute("SELECT 1 FROM image_attempts WHERE id=? AND outcome IN ('http_429','classic_quota_402') LIMIT 1",
                                (key,)).fetchone()
        replacement = db.execute("""SELECT slot FROM image_attempts WHERE id=?
            AND outcome IN ('duplicate','scene_mismatch') ORDER BY rowid LIMIT 1""", (key,)).fetchone()
        slot = index + attempt*3
        db.execute("INSERT INTO image_attempts VALUES(?,?,?,?)", (key,slot,time.time(),"started"))

    seed = int(hashlib.sha256(f"{key}/{index}".encode()).hexdigest()[:7],16)
    # Keep the replacement seed stable across service pauses and restarts.
    if replacement and replacement[0] % 3 == index:
        seed ^= 1
    outcome, delay, retry = "invalid", 0, False
    record = None
    try:
        raw = fetch(prompt, seed)
        try:
            data = decode(raw)
            if not valid_png(data):
                outcome = "invalid"
            elif hashlib.sha256(data).hexdigest()+".png" in names:
                outcome = "duplicate"
            else:
                preview = content_filter.check(data)
                if topic:
                    scene_check.check(data,topic)
                if distinct_preview(preview, previews):
                    outcome = "storage"
                    record = store.save(key, "image.png", data, "image")
                    outcome = "decoded"
                else:
                    outcome = "duplicate"
        except scene_check.Mismatch:
            outcome = "scene_mismatch"
        except scene_check.Unavailable:
            outcome = "scene_unavailable"
        except content_filter.Rejected:
            outcome = "unsafe"
        except content_filter.Unavailable:
            outcome = "filter_unavailable"
        except (FileNotFoundError, subprocess.TimeoutExpired):
            outcome = "decoder"
        except subprocess.CalledProcessError:
            outcome = "invalid"
        except (ValueError,OSError):
            outcome = "storage"
    except urllib.error.HTTPError as error:
        outcome = "http_" + str(error.code)
        delay = retry_seconds(error.headers.get("Retry-After") if error.headers else None)
        retry = error.code in (502,503,504) and attempt<2 and delay is not None and delay<=120
        # Classic documents 402 + Retry-After as a wait for the next free slot.
        # Only repeat the same unauthenticated request, never a payment challenge.
        if error.code == 402 and delay is not None and delay > 0:
            outcome = "classic_quota_402"
        if outcome in ("http_429", "classic_quota_402"):
            # Only one provider-directed pause per approved job, even after a restart.
            retry = not quota_seen and attempt < 2 and delay is not None and 0 < delay <= 120
        error.close()
    except TimeoutError:
        outcome = "timeout"
    except (OSError, http.client.HTTPException):
        outcome = "network"
    except ValueError:
        outcome = "invalid"

    # One quality replacement for reviewed public scenes only. Safety failures
    # and provider refusals never enter this branch.
    if topic and not replacement and attempt < 2 and outcome in ("duplicate", "scene_mismatch"):
        retry = True
    with transaction(database) as db:
        db.execute("UPDATE image_attempts SET outcome=? WHERE id=? AND slot=?", (outcome,key,slot))
        if delay:
            db.execute("INSERT OR REPLACE INTO image_limits VALUES(?,?)", (CLASSIC.name,time.time()+delay))
        if record:
            db.execute("INSERT INTO image_parts VALUES(?,?,?)", (key,index,record["name"]))
            names.append(record["name"])
        # Commit permission to continue with the response and its deadline.
        # A restart must never infer retry permission from an HTTP status alone.
        if retry or (record and len(names) < 3):
            db.execute("UPDATE images SET state='waiting' WHERE id=? AND state='running'", (key,))
            return None, "waiting"
    if not record:
        return None, outcome
    return finish_delivery(store, key, names, topic)


def finish_delivery(store, key, names, topic):
    records = [dict(job_id=key, name=name, sha256=name[:-4], kind="image",
                    bytes=len(store.read(key,name))) for name in names]
    digest = hashlib.sha256(bundle(store,key,records)).hexdigest()
    delivery = dict(screened=content_filter.POLICY, provider=CLASSIC.name, cost=0, artifacts=records, archive_sha256=digest)
    if topic:
        delivery["scene_subject"] = topic
    return delivery, "ready"


def recover_campaign(database, key, visual, reason):
    """Use only a complete matching original set from this owner's local history."""
    if reason not in {"offline", "docs_changed", "docs_unavailable", "decoder_unavailable", "quota_pause", "http_429", "classic_quota_402", "http_502", "http_503", "http_504", "timeout", "network", "unavailable"}:
        return None
    topic = scene_check.subject(visual)
    if not topic:
        return None
    with transaction(database) as db:
        poster_prefix = visual + posters.MARKER
        row = db.execute("""SELECT j.id, i.manifest FROM jobs j JOIN images i ON i.id=j.id
                            WHERE (j.prompt=? OR substr(j.prompt,1,length(?)+1)=?||char(10)
                                   OR substr(j.prompt,1,length(?))=?)
                            AND j.parent IS NULL AND i.state='ready'
                            AND json_extract(i.manifest,'$.recovery') IS NULL
                            AND j.rowid < (SELECT rowid FROM jobs WHERE id=?)
                            ORDER BY j.rowid DESC LIMIT 1""", (visual,visual,visual,poster_prefix,poster_prefix,key)).fetchone()
        if not row:
            return None
        parent, manifest = row
        source = json.loads(manifest)
        if source.get("screened") != content_filter.POLICY or source.get("scene_subject") != topic:
            return None
        poster = source.get("poster") and source.get("provider") == CLASSIC.name
        if poster or (source.get("video_sha256") and source.get("provider") == "FFmpeg"):
            parts = db.execute("SELECT idx,name FROM image_parts WHERE id=? ORDER BY idx", (parent,)).fetchall()
            if [idx for idx,_ in parts] != [0,1,2]:
                return None
            names = [name for _,name in parts]
            expected = source.get("original_sha256" if poster or "designs" in source else "source_sha256")
        elif source.get("provider") == CLASSIC.name and not source.get("video_sha256"):
            names = [record["name"] for record in source["artifacts"]]
            expected = source.get("archive_sha256")
        else:
            return None
    if len(names) != 3 or len(set(names)) != 3 or not all(n.endswith(".png") for n in names):
        return None
    store = ArtifactStore(database+".files")
    if hashlib.sha256(bundle(store,parent,[{"name":n} for n in names])).hexdigest()!=expected:
        return None
    images = [store.read(parent,name) for name in names]
    previews = []
    for data in images:
        preview = content_filter.check(data)
        if not distinct_preview(preview, previews):
            return None
        previews.append(preview)
        scene_check.check(data,topic)
    records = [store.save(key,"image.png",data,"image") for data in images]
    digest = hashlib.sha256(bundle(store,key,records)).hexdigest()
    if digest != expected:
        return None
    with transaction(database) as db:
        db.execute("DELETE FROM image_parts WHERE id=?", (key,))
        db.executemany("INSERT INTO image_parts VALUES(?,?,?)",
                       [(key,index,name) for index,name in enumerate(names)])
    return dict(screened=content_filter.POLICY, provider="local_history", cost=0,
                artifacts=records, scene_subject=topic, archive_sha256=digest,
                recovery=dict(source_job=parent, reason=reason))
