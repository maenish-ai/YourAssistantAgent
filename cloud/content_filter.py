"""Offline check of decoded RGB images. Missing or invalid model fails closed."""
import model_runtime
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


def session():
    with model_runtime.load_lock:
        return _session()


@lru_cache(maxsize=1)
def _session():
    try:
        import numpy
        from PIL import Image
        return model_runtime.load(Path(os.environ["CONTENT_MODEL"]), 88500985, MODEL_SHA256)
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
