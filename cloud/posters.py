"""Keep ad copy out of the provider prompt and preserve all original pixels."""
import hashlib
import io
from pathlib import Path
import tempfile

import ad_service
import content_filter
from image_artifacts import valid_png
import scene_check

MARKER = " | نص محلي | "
PALETTES = (("102939","ffd989"),("133c37","a6f1ce"),("402038","ffc9b5"))


def split(spec):
    visual, marker, copy = spec.partition(MARKER)
    if not marker:
        return visual, None
    lines = ad_service.captions(copy)
    if not scene_check.subject(visual):
        raise ValueError("Unknown poster scene")
    return visual, lines


def compose(scene, lines, palette):
    from PIL import Image
    background, accent = palette
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        (root/"arabic.ttf").write_bytes(ad_service.FONT.read_bytes())
        graph = []
        for i, line in enumerate(lines):
            (root/f"line{i}").write_text(line, encoding="utf-8")
            size = min((38,27,23)[i], 450//len(line))
            ink = accent if i != 1 else "ffffff"
            graph.append(f"drawtext=fontfile=arabic.ttf:textfile=line{i}:expansion=none:"
                         f"text_shaping=1:fontsize={size}:fontcolor=0x{ink}:x=(w-text_w)/2:y={24+i*52}")
        run = ad_service.runner(folder)
        run("ffmpeg","-v","error","-f","lavfi","-i",f"color=c=0x{background}:s=512x192",
            "-vf",",".join(graph),"-frames:v","1","-threads","1","band.png")
        with Image.open(root/"band.png") as band, Image.open(io.BytesIO(scene),formats=["PNG"]) as photo:
            if photo.size != (512,512) or band.size != (512,192):
                raise ValueError("Unexpected dimensions")
            for i in range(3):
                box = band.crop((0,16+52*i,512,68+52*i)).convert("L").point(lambda x: 255 if x>130 else 0).getbbox()
                if not box or box[0]<5 or box[2]>507:
                    raise ValueError("Missing or clipped text")
            page = Image.new("RGBA",(512,704))
            page.paste(photo,(0,0))
            page.paste(band,(0,512))
            result = io.BytesIO()
            page.save(result,format="PNG")
    data = result.getvalue()
    if not valid_png(data):
        raise ValueError("Invalid poster")
    return data


def render(store, key, source, lines, bundle):
    if source.get("screened") != content_filter.POLICY or len(source["artifacts"]) != 3:
        raise ValueError("Unverified sources")
    records = []
    for item,palette in zip(source["artifacts"],PALETTES):
        poster = compose(store.read(key,item["name"]), lines, palette)
        records.append(store.save(key,"poster.png",poster,"image"))
    archive = bundle(store,key,records)
    if len(archive)>4194304:
        raise ValueError("Archive too large")
    return dict(source,artifacts=records,archive_sha256=hashlib.sha256(archive).hexdigest(),
                poster=True,original_sha256=source["archive_sha256"])
