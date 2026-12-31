"""Compose an owner's existing three images offline. Never interpolate user text into filters."""
import json
import content_filter
import os
from pathlib import Path
import re
import subprocess
import tempfile

from artifact_store import ArtifactStore

FONT = Path(os.getenv("MAENISH_FONT", "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Bold.ttf"))


def captions(prompt):
    lines = [part.strip() for part in prompt.split("|")]
    if len(lines) != 3 or not all(re.fullmatch(r"[\u0621-\u063a\u0641-\u0652٠-٩0-9 ،؟!.]{1,24}", line)
                                 and re.search(r"[\u0621-\u063a\u0641-\u064a]", line) for line in lines):
        raise ValueError("Expected three short Arabic lines")
    return lines


def verify_samples(references, frames, audio):
    """Compare the middle of each scene with its input, after downsampling."""
    frame_size = 90 * 135
    if len(references)!=3 or len(frames)!=3*frame_size or len(audio)<29*8000:
        raise ValueError("Incomplete ad samples")
    for i, reference in enumerate(references):
        frame = frames[i*frame_size:(i+1)*frame_size]
        if len(reference)!=8100 or sum(abs(a-b) for a,b in zip(reference,frame)) > 8*8100:
            raise ValueError("Unexpected ad scene")
        # Bright ink in all three text bands. This checks visibility, not wording.
        for row in (98,109,120):
            if max(frame[row*90:(row+10)*90])<52:
                raise ValueError("Missing caption band")
        segment = audio[(i*10+2)*8000:(i*10+8)*8000]
        if max(segment)-min(segment)<4:
            raise ValueError("Silent ad scene")


def check_render(run, references):
    frames = run("ffmpeg","-v","error","-xerror","-i","ad.mp4","-an","-vf",
                 r"select=eq(n\,120)+eq(n\,360)+eq(n\,600),scale=90:135:flags=area,format=gray",
                 "-fps_mode","passthrough","-f","rawvideo","-")
    audio = run("ffmpeg","-v","error","-xerror","-i","ad.mp4","-vn","-ar","8000","-ac","1","-f","u8","-")
    verify_samples(references, frames, audio)


def runner(tmp):
    def run(*args):
        if args[0] == "ffmpeg":
            args = ("ffmpeg", "-filter_threads", "2", "-threads", "2", *args[1:])
        return subprocess.run(args, cwd=tmp, check=True, timeout=90,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL,
                              env={"PATH": os.environ["PATH"], "XDG_CACHE_HOME": tmp}).stdout
    return run


def render(database, key, parent, source, prompt):
    lines = captions(prompt)
    store = ArtifactStore(database+".files")
    if not FONT.is_file() or len(source["artifacts"]) != 3:
        raise ValueError("Missing Arabic font or source images")
    content_filter.verify_source(store,parent,source)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)

        run = runner(tmp)
        (root/"arabic.ttf").write_bytes(FONT.read_bytes())
        references = []
        for i, item in enumerate(source["artifacts"]):
            (root/"scene.png").write_bytes(store.read(parent, item["name"]))
            references.append(run("ffmpeg","-v","error","-i","scene.png","-vf",
                                  "scale=90:90:flags=area,format=gray","-frames:v","1","-f","rawvideo","-"))
            graph = ["scale=720:720", "pad=720:1080:0:0:color=0x092634",
                     "drawbox=x=54:y=757:w=612:h=2:color=0xe8b56a:t=fill"]
            for j, line in enumerate(lines):
                (root/f"line{j}").write_text(line, encoding="utf-8")
                color = "efbd7a" if i == j else "ffffff"
                size = min(48 if i == j else 40, 600 // len(line))
                graph.append(f"drawtext=fontfile=arabic.ttf:textfile=line{j}:expansion=none:"
                             f"text_shaping=1:fontsize={size}:fontcolor=0x{color}:x=(w-text_w)/2:y={792+j*88}")
            graph.extend(["fade=t=in:d=0.5", "fade=t=out:st=9.4:d=0.6", "format=yuv420p"])
            run("ffmpeg", "-loop", "1", "-framerate", "24", "-i", "scene.png", "-vf", ",".join(graph),
                "-frames:v", "240", "-c:v", "libx264", "-threads", "2", "-preset", "veryfast",
                "-crf", "18", "-maxrate", "800k", "-bufsize", "1M", f"{i}.mp4")
        (root/"list").write_text("file 0.mp4\nfile 1.mp4\nfile 2.mp4\n")
        run("ffmpeg", "-f", "concat", "-i", "list", "-f", "lavfi", "-i",
            "anoisesrc=color=pink:d=30:r=48000:amplitude=0.35:seed=234", "-af",
            "highpass=f=85,lowpass=f=3100,tremolo=f=0.16:d=0.88,afade=t=in:d=1,afade=t=out:st=28:d=2",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", "ad.mp4")
        streams = json.loads(run("ffprobe", "-v", "error", "-show_streams", "-of", "json", "ad.mp4"))["streams"]
        if ([s["codec_name"] for s in streams] != ["h264", "aac"]
                or streams[0]["nb_frames"] != "720"
                or not all(abs(float(s["duration"])-30) < 0.05 for s in streams)
                or (root/"ad.mp4").stat().st_size > 4194304):
            raise ValueError("Invalid ad")
        check_render(run, references)
        record = store.save(key, "ad.mp4", (root/"ad.mp4").read_bytes(), "video")
        return dict(screened=content_filter.POLICY, provider="FFmpeg", cost=0, artifacts=[record], video_sha256=record["sha256"])


def probe(scene):
    """Exercise the installed video pipeline with a local frame and no owner text."""
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        (root / "arabic.ttf").write_bytes(FONT.read_bytes())
        (root / "scene.png").write_bytes(scene)
        (root / "line").write_text("اختبار", encoding="utf-8")

        run = runner(folder)
        run("ffmpeg", "-v", "error", "-i", "scene.png",
            "-f", "lavfi", "-i", "anoisesrc=color=pink:d=0.1:r=48000",
            "-vf", "format=yuv420p,drawtext=fontfile=arabic.ttf:textfile=line:"
                   "text_shaping=1:expansion=none:fontsize=40:fontcolor=white",
            "-c:v", "libx264", "-threads", "2", "-c:a", "aac", "probe.mp4")
        streams = json.loads(run("ffprobe", "-v", "error", "-show_streams",
                                 "-of", "json", "probe.mp4")).get("streams", [])
        if [s.get("codec_name") for s in streams] != ["h264", "aac"]:
            raise ValueError("Missing video or audio")
