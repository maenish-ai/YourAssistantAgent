"""Only public, explicitly approved descriptions. Single worker per egress IP."""
import hashlib
import io
import zipfile
import os
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

from artifact_pipeline import register_images
from artifact_store import ArtifactStore
from provider_router import Provider, ProviderRouter

CLASSIC = Provider("Pollinations Classic", "image",
    "https://github.com/pollinations/pollinations/blob/master/APIDOCS.md",
    "https://pollinations.ai/terms", "2026-12-30", True, True, enabled=True)
CONSENT = "pollinations-public-v1"
MAX_SIZE = 4 * 1024 * 1024


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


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


def init_images(db):
    db.execute("CREATE TABLE IF NOT EXISTS images(id TEXT PRIMARY KEY, state TEXT, manifest TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS image_attempts(id TEXT, slot INTEGER, started REAL, outcome TEXT, PRIMARY KEY(id,slot))")
    db.execute("UPDATE images SET state='interrupted' WHERE state='running'")


def bundle(store, key, records):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for i, record in enumerate(records, 1):
            archive.writestr(zipfile.ZipInfo(f"image-{i}.png"), store.read(key, record["name"]))
    return buffer.getvalue()


def generate(database, key, prompt):
    store = ArtifactStore(database+".files")
    def operation(provider):
        with tempfile.TemporaryDirectory() as directory:
            paths = []
            for index in range(3):
                seed = int(hashlib.sha256(f"{key}/{index}".encode()).hexdigest()[:7],16)
                path = Path(directory)/f"image-{index+1}.png"
                for attempt in range(3):
                    slot = index + attempt * 3
                    with sqlite3.connect(database) as db:
                        last = db.execute("SELECT MAX(started) FROM image_attempts").fetchone()[0]
                    if last:
                        time.sleep(max(0, last + 46 - time.time()))
                    with sqlite3.connect(database) as db:
                        db.execute("INSERT INTO image_attempts VALUES(?,?,?,?)",(key,slot,time.time(),"started"))
                    outcome = "invalid_or_unreachable"
                    try:
                        path.write_bytes(decode(fetch(prompt,seed)))
                        paths.append(path)
                        outcome = "decoded"
                        break
                    except urllib.error.HTTPError as error:
                        outcome = "http_" + str(error.code)
                        if error.code not in (502,503,504) or attempt == 2:
                            raise
                        delay = error.headers.get("Retry-After")
                        if delay:
                            if not delay.isdecimal() or int(delay) > 120:
                                raise
                            time.sleep(int(delay))
                    finally:
                        with sqlite3.connect(database) as db:
                            db.execute("UPDATE image_attempts SET outcome=? WHERE id=? AND slot=?",(outcome,key,slot))
            records = register_images(store,key,paths)["artifacts"]
            digest = hashlib.sha256(bundle(store,key,records)).hexdigest()
            return dict(provider=provider.name, cost=0, artifacts=records, archive_sha256=digest)
    return ProviderRouter([CLASSIC]).execute("image",operation)[1]
