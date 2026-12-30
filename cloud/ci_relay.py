"""CI-only transfer of one synthetic project, never the DB, keys or history."""
import base64
import hashlib
import json
import os
import sqlite3
import sys
import uuid

import agent
from artifact_store import ArtifactStore

SPECS = {
    "windows": "حاسبة المساحة | الطول | العرض | x*y",
    "android": "حاسبة الخصم | السعر | النسبة | x*(1-y/100)",
}


def relay(mode, origin):
    if os.getenv("GITHUB_ACTIONS") != "true":
        raise RuntimeError("CI fixtures only")
    spec = SPECS[origin]
    store = ArtifactStore(agent.DB+".files")
    if mode == "export":
        with sqlite3.connect(agent.DB) as db:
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
        with sqlite3.connect(agent.DB) as db:
            db.execute("INSERT INTO jobs(id,prompt,result) VALUES(?,?,?)",(key,spec,"CI "+origin))
            db.execute("INSERT INTO projects VALUES(?,'ready',?)",(key,manifest))
    else:
        raise ValueError(mode)
    print(mode,origin,digest)


if __name__ == "__main__":
    relay(*sys.argv[1:])
