"""Single-owner local command. No listener, account, or background service."""
import argparse
import hashlib
import json
import os
import owner_runtime
from pathlib import Path
from job_store import transaction
import tempfile
import time
import uuid

import agent
import image_service
import planner
import posters
from artifact_store import ArtifactStore


def export(key, manifest):
    if "source_sha256" in manifest:
        parts = manifest.get("designs")
        if parts is None:
            with transaction(agent.DB) as db:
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


def run(text, confirm=input, *, offline=False):
    proposal = planner.propose(text)
    if not proposal or proposal[0] == "clarify":
        print(proposal[1] if proposal else "اختر ثلاث صور أو فيديو إعلانياً أو حاسبة")
        return 1
    action, spec = proposal
    project = action == "calculator"
    visual, poster_lines = posters.split(spec.splitlines()[0]) if not project else ("",None)
    if offline:
        if action != "campaign" and not poster_lines:
            print("اختر وصف إعلان مدعوماً لإعادة تركيبه من صور محفوظة")
            return 1
        print(" | ".join(poster_lines) if poster_lines else spec.splitlines()[1])
    elif not project:
        if action == "campaign":
            print("نص محلي",spec.splitlines()[1])
        if poster_lines:
            print("نص محلي", " | ".join(poster_lines))
        if visual in (".", "..") or len(visual.encode()) > 1200:
            return 1
        print("سيُرسل الوصف العام التالي إلى Pollinations Classic لتوليد ثلاث صور ضمن الحصة المجانية")
        print(json.dumps(visual, ensure_ascii=False))
        if confirm("تجنّب المعلومات الخاصة. اكتب نعم للموافقة على الإرسال وإعادة المحاولة المحدودة: ").strip() != "نعم":
            return 1
    agent.init()
    table = "projects" if project else "images"
    with transaction(agent.DB) as db:
        pending = None if offline else db.execute(f"""SELECT id FROM jobs JOIN {table} USING(id)
            WHERE prompt=? AND result IS NULL AND parent IS NULL AND state!='offline'""", (spec,)).fetchone()
        key = pending[0] if pending else str(uuid.uuid4())
        if not pending:
            db.execute("INSERT INTO jobs(id,prompt) VALUES(?,?)", (key,spec))
            db.execute(f"INSERT INTO {table} VALUES(?,?,NULL)", (key,"offline" if offline else "queued"))
    while True:
        worked = agent.process(only_id=key)
        with transaction(agent.DB) as db:
            result, raw = db.execute(f"""SELECT result,manifest FROM jobs JOIN {table}
                USING(id) WHERE id=?""", (key,)).fetchone()
            if result is not None:
                print(result)
                if not raw:
                    return 1
                manifest = json.loads(raw)
                export(key, manifest)
                if poster_lines and not manifest.get("poster"):
                    return 2
                if action == "campaign":
                    combined = spec.splitlines()[1].startswith(planner.COMBINED)
                    if "video_sha256" not in manifest or (combined and not manifest.get("designs")):
                        return 2
                return 0
            stats = image_service.progress(db, key)
        delay = stats["retry_after"]
        print(f"{stats['completed']}/3 • الانتظار بالثواني {delay}", flush=True)
        if delay > 120 or (not worked and not delay):
            print("أعد نفس الطلب لاحقاً لاستئناف الانتظار")
            return 2
        time.sleep(delay)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline-ad", action="store_true")
    args = parser.parse_args()
    root = owner_runtime.directory()
    text = input("طلبك: ").strip()
    with owner_runtime.exclusive(root):
        agent.DB = str(root / "jobs.sqlite")
        return run(text, offline=args.offline_ad)


if __name__ == "__main__":
    raise SystemExit(main())
