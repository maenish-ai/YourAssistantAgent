"""CI-only transfer of one synthetic project, never the DB, keys or history."""
import base64
import hashlib
import json
import os
from job_store import transaction
import sys
import uuid

import agent
import content_filter
from artifact_store import ArtifactStore

SPECS = {
    "windows": "حاسبة المساحة | الطول | العرض | x*y",
    "android": "حاسبة الخصم | السعر | نسبة الخصم | x*(1-y/100)",
}


def transport_png(seed):
    """Uncompressed RGBA8 fixture, close to the largest 512px source file."""
    import random
    import struct
    import zlib
    from test_image_artifacts import chunk
    rng = random.Random(seed)
    header = struct.pack(">IIBBBBB", 512, 512, 8, 6, 0, 0, 0)
    pixels = b"".join(b"\0" + rng.randbytes(512 * 4) for _ in range(512))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(pixels, level=0)) + chunk(b"IEND", b""))


def transport_mp4(data):
    """Exercise the exact download limit with an ISO BMFF free-space box."""
    gap = 4194304 - len(data)
    if gap < 8 or data[4:8] != b"ftyp":
        raise ValueError("Unexpected MP4 fixture")
    return data + gap.to_bytes(4, "big") + b"free" + bytes(gap - 8)


def add_media(db, store):
    """CI-only generated transport fixtures. No external media provider."""
    import imageio_ffmpeg
    import subprocess
    import tempfile
    from pathlib import Path
    from image_service import bundle

    images, video, newest = (str(uuid.uuid4()) for _ in range(3))
    records = [store.save(images, "sample.png", transport_png(i), "image") for i in (1, 110, 240)]
    archive = hashlib.sha256(bundle(store, images, records)).hexdigest()
    sources = [store.save(video, "source.png", transport_png(i), "image") for i in (11, 80, 175)]
    source_digest = hashlib.sha256(bundle(store, video, sources)).hexdigest()
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder)/"sample.mp4"
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-f", "lavfi",
                        "-i", "color=c=blue:s=160x120:r=24:d=30", "-c:v", "libx264",
                        "-pix_fmt", "yuv420p", str(path)], timeout=45, check=True)
        item = store.save(video, "sample.mp4", transport_mp4(path.read_bytes()), "video")
    for key, parent, title, delivery in [
        (images, None, "CI images", dict(artifacts=records, archive_sha256=archive)),
        (video, None, "CI video", dict(artifacts=[item], video_sha256=item["sha256"],
                                      scene_subject="synthetic", source_sha256=source_digest))]:
        delivery["screened"] = content_filter.POLICY  # synthetic CI-only media
        db.execute("INSERT INTO jobs(id,parent,prompt,result) VALUES(?,?,?,?)",(key,parent,title,"ready"))
        db.execute("INSERT INTO images VALUES(?,'ready',?)",(key,json.dumps(delivery)))
    db.executemany("INSERT INTO image_parts VALUES(?,?,?)",
                   [(video, i, source["name"]) for i, source in enumerate(sources)])
    db.execute("INSERT INTO jobs(id,prompt,result) VALUES(?,'newer','CI text')",(newest,))


def relay(mode, origin):
    if os.getenv("GITHUB_ACTIONS") != "true":
        raise RuntimeError("CI fixtures only")
    spec = SPECS[origin]
    store = ArtifactStore(agent.DB+".files")
    if mode == "receive":
        import tempfile
        from pathlib import Path
        import receive_once
        import create_once
        import threading
        creation_db = agent.DB + ".creation"
        key, digest, _ = os.environ["FIXTURE"].split(":")
        if str(uuid.UUID(key)) != key:
            raise ValueError("Invalid fixture ID")
        with transaction(agent.DB) as db:
            manifest = db.execute("SELECT manifest FROM projects WHERE id=? AND state='ready'", (key,)).fetchone()[0]
        if json.loads(manifest)["project_sha256"] != digest:
            raise ValueError("Project mismatch")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            agent.DB = str(root / "jobs.sqlite")
            agent.init()
            with transaction(agent.DB) as db:
                db.execute("INSERT INTO jobs(id,prompt,result) VALUES(?,?,?)", (key,spec,"private"))
                db.execute("INSERT INTO projects VALUES(?,'ready',?)", (key,manifest))
            (root / key).mkdir()
            (root / key / "project.zip").write_bytes(store.read(key, digest+".zip"))
            delivery = receive_once.snapshot(root, key)
        agent.DB = creation_db
        agent.init()
        cert, private_key = os.environ["AGENT_CERT"], os.environ["AGENT_KEY"]
        with receive_once.create("127.0.0.1", 8788, cert, private_key, delivery) as server, \
                create_once.create("127.0.0.1", 8789, None, None) as creation:
            server.token = creation.token = os.environ["AGENT_TOKEN"]
            (Path(os.environ["RUNNER_TEMP"]) / "session-pin.txt").write_text(creation.pairing.split(".")[1])
            threading.Thread(target=create_once.execute, args=(creation,), daemon=True).start()
            threading.Thread(target=creation.serve_forever, daemon=True).start()
            server.serve_forever()
        return
    if mode == "export":
        with transaction(agent.DB) as db:
            if origin == "android":
                jobs = db.execute("SELECT id,parent FROM jobs ORDER BY rowid").fetchall()
                if len(jobs) != 4 or jobs[2][1] != jobs[0][0]:
                    raise ValueError("Incorrect Android job count or parent")
            rows = db.execute("SELECT id,manifest FROM projects JOIN jobs USING(id) "
                              "WHERE state='ready' AND prompt=?", (spec,)).fetchall()
        [(key, manifest)] = rows
        digest = json.loads(manifest)["project_sha256"]
        data = store.read(key,digest+".zip")
        if len(data)>8192:
            raise ValueError("Unexpected fixture size")
        with open(os.environ["GITHUB_OUTPUT"],"a", encoding="utf8") as out:
            print("fixture="+key+":"+digest+":"+base64.b64encode(data).decode(), file=out)
    elif mode == "import":
        key, digest, payload = os.environ["FIXTURE"].split(":")
        data = base64.b64decode(payload,validate=True)
        if (str(uuid.UUID(key)) != key or len(data)>8192 or not data.startswith(b"PK")
                or hashlib.sha256(data).hexdigest()!=digest):
            raise ValueError("Invalid fixture")
        record = store.save(key,"project.zip",data,"project")
        manifest = json.dumps(dict(project_sha256=digest,artifacts=[record]))
        with transaction(agent.DB) as db:
            db.execute("INSERT INTO jobs(id,prompt,result) VALUES(?,?,?)",(key,spec,"CI "+origin))
            db.execute("INSERT INTO projects VALUES(?,'ready',?)",(key,manifest))
            add_media(db,store)
    else:
        raise ValueError(mode)
    print(mode,origin,digest)


if __name__ == "__main__":
    relay(*sys.argv[1:])
