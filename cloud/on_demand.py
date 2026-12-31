"""Single-owner Linux command. No listener, account, or background service."""
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import time
import uuid

import agent
import image_service
import planner
from artifact_store import ArtifactStore


def export(key, manifest):
    if "source_sha256" in manifest:
        with sqlite3.connect(agent.DB) as db:
            parts = [{"name": row[0]} for row in db.execute(
                "SELECT name FROM image_parts WHERE id=? ORDER BY idx", (key,))]
        if len(parts) != 3:
            raise ValueError("Missing campaign images")
        export(key, dict(archive_sha256=manifest["source_sha256"], artifacts=parts))
    store = ArtifactStore(agent.DB + ".files")
    if "archive_sha256" in manifest:
        name, digest = "images.zip", manifest["archive_sha256"]
        data = image_service.bundle(store, key, manifest["artifacts"])
    else:
        name, digest = (("ad.mp4", manifest["video_sha256"]) if "video_sha256" in manifest
                        else ("project.zip", manifest["project_sha256"]))
        data = store.read(key, manifest["artifacts"][0]["name"])
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("Invalid delivery digest")
    folder = Path(agent.DB).parent / key
    folder.mkdir(mode=0o700, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as tmp:
        tmp.write(data)
    os.replace(tmp.name, folder / name)
    print(folder / name, digest)
    return folder / name


def run(text, confirm=input):
    proposal = planner.propose(text)
    if not proposal or proposal[0] == "clarify":
        print(proposal[1] if proposal else "اختر ثلاث صور أو فيديو إعلانياً أو حاسبة")
        return 1
    action, spec = proposal
    project = action == "calculator"
    if not project:
        visual = spec.splitlines()[0]
        if visual in (".", "..") or len(visual.encode()) > 1200:
            return 1
        print("سيُرسل الوصف العام التالي إلى Pollinations Classic لتوليد ثلاث صور ضمن الحصة المجانية")
        print(json.dumps(visual, ensure_ascii=False))
        if confirm("تجنّب المعلومات الخاصة. اكتب نعم للموافقة على الإرسال وإعادة المحاولة المحدودة: ").strip() != "نعم":
            return 1
    agent.init()
    table = "projects" if project else "images"
    with sqlite3.connect(agent.DB) as db:
        pending = db.execute(f"""SELECT id FROM jobs JOIN {table} USING(id)
            WHERE prompt=? AND result IS NULL AND parent IS NULL""", (spec,)).fetchone()
        key = pending[0] if pending else str(uuid.uuid4())
        if not pending:
            db.execute("INSERT INTO jobs(id,prompt) VALUES(?,?)", (key,spec))
            db.execute(f"INSERT INTO {table} VALUES(?,'queued',NULL)", (key,))
    while True:
        worked = agent.process(only_id=key)
        with sqlite3.connect(agent.DB) as db:
            result, raw = db.execute(f"""SELECT result,manifest FROM jobs JOIN {table}
                USING(id) WHERE id=?""", (key,)).fetchone()
            if result is not None:
                print(result)
                if not raw:
                    return 1
                manifest = json.loads(raw)
                export(key, manifest)
                return 2 if action == "campaign" and "video_sha256" not in manifest else 0
            stats = image_service.progress(db, key)
        delay = stats["retry_after"]
        print(f"{stats['completed']}/3 • الانتظار بالثواني {delay}", flush=True)
        if delay > 120 or (not worked and not delay):
            print("أعد نفس الطلب لاحقاً لاستئناف الانتظار")
            return 2
        time.sleep(delay)


def main():
    import fcntl
    root = Path.home() / ".local/share/maenish-demand"
    os.umask(0o077)
    root.mkdir(parents=True, exist_ok=True)
    if root.is_symlink() or root.stat().st_uid != os.getuid() or root.stat().st_mode & 0o077:
        raise SystemExit("يلزم مجلد خاص بالمالك")
    text = input("طلبك: ").strip()
    with (root / "worker.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("هناك مهمة قيد التنفيذ")
        agent.DB = str(root / "jobs.sqlite")
        return run(text)


if __name__ == "__main__":
    raise SystemExit(main())
