"""Offline check of decoded RGB images. Missing or invalid model fails closed."""
import hashlib
import io
import os
from functools import lru_cache
from pathlib import Path

MODEL_SHA256 = "d25aa73fe1eec78459e35ff911e2af98f652ee919b48d9c54316c86d5ff435fa"
POLICY = "vit384-int8-005-v1"


class Unavailable(ValueError):
    pass


class Rejected(ValueError):
    pass


@lru_cache(maxsize=1)
def session():
    try:
        import onnxruntime as ort
        import numpy
        from PIL import Image
        path = Path(os.environ["CONTENT_MODEL"])
        if not path.is_absolute() or path.stat().st_size != 88500985:
            raise ValueError()
        model = path.read_bytes()
        if hashlib.sha256(model).hexdigest() != MODEL_SHA256:
            raise ValueError()
        ort.disable_telemetry_events()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        return ort.InferenceSession(model, options, providers=["CPUExecutionProvider"])
    except Exception as exc:
        raise Unavailable("Content filter unavailable") from exc


def check(data):
    """Reject unsafe content and return a small RGB preview for local comparisons."""
    runner = session()
    try:
        from PIL import Image
        import numpy as np
        with Image.open(io.BytesIO(data), formats=["PNG"]) as image:
            if image.size != (512,512):
                raise ValueError()
            rgb = image.convert("RGB").resize((384,384), Image.Resampling.BILINEAR)
            preview = rgb.resize((32,32), Image.Resampling.BOX).tobytes()
            pixels = np.asarray(rgb, dtype=np.float32).transpose(2,0,1)[None]/127.5-1
        logits = runner.run(None, {"pixel_values":pixels})[0]
        if logits.shape != (1,2) or not np.isfinite(logits).all():
            raise ValueError()
        # Model labels are [sfw, nsfw]. Require >95% confidence for the first.
        scores = np.exp(logits[0]-logits.max())
        safe = scores[0]/scores.sum() > 0.95
    except Exception as exc:
        raise Unavailable("Image check failed") from exc
    if not safe:
        raise Rejected("Unsafe or uncertain image")
    return preview


def verify_source(store, key, delivery):
    if delivery.get("screened") != POLICY:
        if len(delivery.get("artifacts", [])) != 3:
            raise Rejected("Unverified legacy media")
        for item in delivery["artifacts"]:
            check(store.read(key,item["name"]))
