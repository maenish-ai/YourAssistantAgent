"""Opt-in CI probe. Only fixed public descriptions, no owner profile or uploads."""
import hashlib
import json
import os
from pathlib import Path
from job_store import transaction
import subprocess
import sys
import tempfile
import threading
import zipfile

import agent
import content_filter
import create_once
import image_service
import scene_check


def models(root):
    for env, filename, source, expected in (
        ("CONTENT_MODEL", "safety.onnx", "AdamCodd/vit-base-nsfw-detector/resolve/8587de998f441aac03fdd57a85d2e4cb808c7d64/onnx/model_int8.onnx", content_filter.MODEL_SHA256),
        ("SCENE_MODEL", "scene.onnx", "Xenova/clip-vit-base-patch32/resolve/6b7c523703ae26e39be4b03774966f8571c7f523/onnx/model_quantized.onnx", scene_check.MODEL_SHA256),
    ):
        target = root / filename
        subprocess.run(["curl.exe" if os.name=="nt" else "curl", "-fsSL", "--max-time", "180",
                        "--retry", "2", "-o", str(target), "https://huggingface.co/" + source],
                       check=True, timeout=400)
        if hashlib.sha256(target.read_bytes()).hexdigest() != expected:
            raise ValueError("Model mismatch")
        os.environ[env] = str(target)
    content_filter.session()
    scene_check.session()


def verify(root, topic, received, video_digest=None):
    with transaction(agent.DB) as db:
        rows = db.execute("SELECT id,manifest FROM images WHERE state='ready'").fetchall()
        attempts = db.execute("SELECT started,outcome FROM image_attempts ORDER BY started").fetchall()
    print("Image outcomes", [row[1] for row in attempts], flush=True)
    if len(rows)!=1 or sum(outcome=="decoded" for _,outcome in attempts)!=3 or any(b[0]-a[0]<45 for a,b in zip(attempts,attempts[1:])):
        raise RuntimeError("No verified delivery or invalid spacing")
    key, raw = rows[0]
    manifest = json.loads(raw)
    campaign = video_digest is not None
    if (manifest["provider"]!=("FFmpeg" if campaign else image_service.CLASSIC.name) or manifest["cost"]!=0
            or manifest.get("scene_subject")!=topic or manifest.get("screened")!=content_filter.POLICY):
        raise ValueError("Unexpected provenance")
    archive = root / key / "images.zip"
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    if digest!=manifest["source_sha256" if campaign else "archive_sha256"] or digest!=received:
        raise ValueError("Client and server ZIP mismatch")
    with zipfile.ZipFile(archive) as z:
        if z.namelist()!=["image-1.png","image-2.png","image-3.png"]:
            raise ValueError("Missing files")
        previews = []
        for name in z.namelist():
            image = z.read(name)
            preview = content_filter.check(image)
            scene_check.check(image,topic)
            if not image_service.distinct_preview(preview, previews):
                raise ValueError("Duplicate")
            previews.append(preview)
    if campaign:
        video = root / key / "ad.mp4"
        actual = hashlib.sha256(video.read_bytes()).hexdigest()
        if actual!=video_digest or actual!=manifest["video_sha256"] or manifest.get("recovery"):
            raise ValueError("Campaign mismatch")
        streams = json.loads(subprocess.check_output(
            ["ffprobe","-v","error","-show_streams","-of","json",str(video)],timeout=30))["streams"]
        if ([s["codec_name"] for s in streams]!=["h264","aac"] or streams[0]["nb_frames"]!="720"
                or not all(abs(float(s["duration"])-30)<0.05 for s in streams)):
            raise ValueError("Unexpected streams")
        print("Verified saved client MP4",actual,[s["duration"] for s in streams],flush=True)
    print("Verified live client ZIP",topic,digest,flush=True)


def probe(root, platform):
    if platform=="windows-campaign":
        content_filter.session()
        scene_check.session()
    else:
        models(root)
    agent.DB = str(root/"jobs.sqlite")
    agent.init()
    campaign = platform in ("campaign","windows-campaign")
    video_digest = None
    topic = "boat" if not platform.startswith("windows") else "lighthouse"
    with create_once.create("127.0.0.1",8790,None,None) as server:
        # The probe can only send the fixed plan for this platform.
        fetch = image_service.fetch
        def approved(prompt,seed):
            if prompt!=scene_check.IMAGE_PLANS["قارب شراعي" if topic=="boat" else "منارة"][1]:
                raise ValueError("Unexpected public description")
            return fetch(prompt,seed)
        image_service.fetch = approved
        worker = threading.Thread(target=create_once.execute,args=(server,),daemon=True)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        worker.start()
        try:
            if not platform.startswith("windows"):
                subprocess.run(["adb","reverse","tcp:8790","tcp:8790"],check=True)
                subprocess.run(["adb","shell","am","force-stop","ai.maenish.cloud"],check=True)
                # Pass only a public fingerprint to instrumentation. The test token
                # is valid exclusively on this throwaway loopback process.
                server.token = "b"*32
                runner = subprocess.run(["adb","shell","am","instrument","-w","-e","pin",
                    server.pairing.split(".")[1],"-e","campaign","yes" if campaign else "no","-e","class","ai.maenish.cloud.RecoveryTest#liveImages",
                    "ai.maenish.cloud.test/androidx.test.runner.AndroidJUnitRunner"],
                    capture_output=True,text=True,timeout=580)
                print(runner.stdout[-1200:])
                log = subprocess.check_output(["adb","logcat","-d","-s","LiveImages:I"],text=True)
                hashes = [line.split("ZIP_SHA256=")[1].strip() for line in log.splitlines() if "ZIP_SHA256=" in line]
                if campaign:
                    videos = [line.split("MP4_SHA256=")[1].strip() for line in log.splitlines() if "MP4_SHA256=" in line]
                    video_digest = videos[-1] if videos else ""
                received = hashes[-1] if hashes and "OK (1 test)" in runner.stdout else ""
            else:
                proof = root/"saved"
                proof.mkdir()
                runner = subprocess.run([str(Path("../windows/Verify.exe").resolve()),"--smoke","--live-images"],
                    env=dict(os.environ, CI_PAIR=server.pairing, CI_PROOF=str(proof),
                             CI_CAMPAIGN="yes" if campaign else "no"),timeout=580)
                def saved(name):
                    path = proof / name
                    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() and runner.returncode==0 else ""
                received = saved("images.zip")
                if campaign:
                    video_digest = saved("ad.mp4")
            worker.join(5)
            verify(root,topic,received,video_digest)
        finally:
            server.shutdown()


if __name__=="__main__":
    if os.getenv("GITHUB_ACTIONS")!="true" or sys.argv[1:] not in (["android"],["windows"],["campaign"],["windows-campaign"]):
        raise SystemExit("Opt-in CI only")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        probe(Path(folder).resolve(),sys.argv[1])
