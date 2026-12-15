"""Independent, noncommercial research probe on unmodified QRCD v1.2 pairs."""
import math

from tools.qrcd_data import load
from tools.qrcd_metrics import summarize
from tools.xquad_encoder import encode

REVISION = '24bce063cd52087e62e42d0e5cb7abee26aa2845'
BASE = 'https://gitlab.com/api/v4/projects/bigirqu%2Fquran-qa-2023/repository/files/'


def fetch(root, download):
    for split in ('train', 'dev', 'test_gold'):
        filename = f'Task-B%2Fdata%2FQQA23_TaskB_qrcd_v1.2_{split}.jsonl'
        download(f'{BASE}{filename}/raw?ref={REVISION}', root / split, 1_100_000)


def score_pairs(rows, encoder):
    # Each partition has its own batches. Dynamic quantization can depend on
    # other texts in the batch, so even shared passages are encoded afresh.
    texts = list(dict.fromkeys(text for question, passage, _ in rows for text in (question, passage)))
    cache = dict(zip(texts, encoder(texts), strict=True))
    for vector in cache.values():
        if len(vector) != 384 or not math.isclose(math.hypot(*vector), 1, rel_tol=1e-6):
            raise ValueError('Invalid MiniLM embedding')
    scores = []
    for question, passage, label in rows:
        cosine = math.fsum(a * b for a, b in zip(cache[question], cache[passage], strict=True))
        scores.append((max(-1., min(1., cosine)), label))
    return scores


def evaluate(root):
    datasets = load(root)
    scores = {name: score_pairs(rows, lambda texts: encode(root, texts))
              for name, rows in datasets.items()}
    return dict(summarize(scores), protocol='qrcd-pairs-v1', revision=REVISION)
