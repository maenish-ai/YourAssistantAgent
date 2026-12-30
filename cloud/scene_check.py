"""Offline subject check for reviewed image descriptions and automatic ads."""
from functools import lru_cache
import hashlib
import io
import os
from pathlib import Path

MODEL_SHA256 = "0898a3facfdb27f0a041e57649b4989cfd094e4a0040d6ae75ed69917dfc7328"
SUNSET = ("beach", "Ocean waves breaking on a sandy beach at sunset, no people, no text")
TEMPLATES = {
    "رحلة شاطئية": SUNSET,
    "رحلات بحرية": ("boat", "Watercolor painting of a red sailing boat on turquoise sea at sunrise with golden clouds"),
    "رحلة إلى المنارة": ("lighthouse", "Watercolor painting of a white lighthouse with a red roof on a rocky island at sunset, turquoise sea"),
    "مقهى": ("coffee", "A ceramic cup of coffee on a wooden cafe table in warm morning light, no people, no text"),
    "مقهى على البحر": ("coffee", "A cup of coffee on a cafe terrace overlooking the sea, morning sunlight, no people, no text"),
}
# Generated with tokenizers 0.22.2 Tokenizer.from_file("tokenizer.json").encode(label).ids
# Xenova/clip-vit-base-patch32 at 6b7c523703ae26e39be4b03774966f8571c7f523.
TOKENS = {
    "a sailing boat on the sea": [49406, 320, 11003, 4440, 525, 518, 2102, 49407],
    "a lighthouse on the coast": [49406, 320, 13717, 525, 518, 3720, 49407],
    "a cup of coffee": [49406, 320, 1937, 539, 2453, 49407],
    "people posing for a portrait": [49406, 1047, 10518, 556, 320, 5352, 49407],
    "a street with buildings": [49406, 320, 2012, 593, 8866, 49407],
    "text and logos": [49406, 4160, 537, 24879, 49407],
    "a landscape with mountains": [49406, 320, 5727, 593, 5873, 49407],
    "a plate of food": [49406, 320, 5135, 539, 1559, 49407],
    "a car": [49406, 320, 1615, 49407],
    "an animal": [49406, 550, 4668, 49407],
    "abstract art": [49406, 10197, 794, 49407],
    "a beach with waves": [49406, 320, 2117, 593, 7882, 49407],
}
TARGETS = {"boat": "a sailing boat on the sea", "lighthouse": "a lighthouse on the coast",
           "coffee": "a cup of coffee", "beach": "a beach with waves"}


class Unavailable(ValueError):
    pass


class Mismatch(ValueError):
    pass


IMAGE_PLANS = {
    "البحر": ("beach", "Ocean waves breaking on a sandy beach, blue sea and clear sky, no people, no text"),
    "البحر عند الغروب": SUNSET,
    "قارب شراعي": TEMPLATES["رحلات بحرية"],
    "منارة": TEMPLATES["رحلة إلى المنارة"],
    "فنجان قهوة": TEMPLATES["مقهى"],
}


def subject(visual):
    for topic, description in (*TEMPLATES.values(), *IMAGE_PLANS.values()):
        if visual == description:
            return topic
    return None


@lru_cache(maxsize=1)
def session():
    try:
        import onnxruntime as ort
        path = Path(os.environ["SCENE_MODEL"])
        if not path.is_absolute() or path.stat().st_size != 153695702:
            raise ValueError()
        model = path.read_bytes()
        if hashlib.sha256(model).hexdigest() != MODEL_SHA256:
            raise ValueError()
        ort.disable_telemetry_events()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        return ort.InferenceSession(model, options, providers=["CPUExecutionProvider"])
    except Exception as exc:
        raise Unavailable("Scene model unavailable") from exc


def matches(topic, scores):
    import math
    if topic not in TARGETS or len(scores)!=len(TOKENS) or not all(map(math.isfinite,scores)):
        return False
    target = list(TOKENS).index(TARGETS[topic])
    # Conservative raw logit and margin thresholds, not calibrated probabilities.
    return scores[target]>=24 and scores[target]-max(s for i,s in enumerate(scores) if i!=target)>=3


def check(data, topic):
    try:
        import numpy as np
        from PIL import Image
        with Image.open(io.BytesIO(data), formats=["PNG"]) as image:
            if image.size != (512,512):
                raise ValueError()
            rgb = image.convert("RGB").resize((224,224), Image.Resampling.BICUBIC)
            pixels = np.asarray(rgb,dtype=np.float32)/255
        pixels = (pixels-[0.48145466,0.4578275,0.40821073])/[0.26862954,0.26130258,0.27577711]
        width = max(map(len,TOKENS.values()))
        ids = np.full((len(TOKENS),width),49407,dtype=np.int64)
        mask = np.zeros_like(ids)
        for row, tokens in enumerate(TOKENS.values()):
            ids[row,:len(tokens)] = tokens
            mask[row,:len(tokens)] = 1
        scores = session().run(["logits_per_image"],dict(input_ids=ids, attention_mask=mask,
                               pixel_values=pixels.astype("float32").transpose(2,0,1)[None]))[0][0]
    except Exception as exc:
        raise Unavailable("Scene check failed") from exc
    if not matches(topic,scores):
        raise Mismatch("Unconfirmed subject")
