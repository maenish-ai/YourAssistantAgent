"""Single-process offline XQuAD evaluation with one in-memory encoding pass."""
import math
from unittest.mock import patch

from yaa_lite.agent import semantic_memory
from tools.evaluate_xquad_memory import aligned, evaluate


def evaluate_cached(datasets, encode, *, diagnostics=False):
    """Batch the exact inputs to the production ranker. Run in an isolated evaluator."""
    passages, questions, keys = aligned(datasets)
    groups = {rows[key][0] // 20 for rows in questions.values() for key in keys}
    unique = dict.fromkeys(rows[key][1].strip() for rows in questions.values() for key in keys)
    for notes in passages.values():
        for index, note in enumerate(notes):
            if index // 20 in groups and note['content']:
                unique[note['content']] = None

    vectors = encode(list(unique))
    if not isinstance(vectors, list) or len(vectors) != len(unique):
        raise ValueError('Unexpected embedding count')
    dimensions = None
    for vector in vectors:
        if not isinstance(vector, list) or not 1 <= len(vector) <= 4096:
            raise ValueError('Invalid embedding shape')
        if dimensions is None:
            dimensions = len(vector)
        if len(vector) != dimensions:
            raise ValueError('Inconsistent embedding dimensions')
        if any(type(v) not in (int, float) or abs(v) > 2 or not math.isfinite(v) for v in vector):
            raise ValueError('Invalid embedding value')
        if not math.isclose(math.hypot(*vector), 1, rel_tol=1e-5):
            raise ValueError('Expected L2-normalized embeddings')

    cache = dict(zip(unique, vectors))

    def lookup(texts):
        return [cache[text] for text in texts]

    with patch.object(semantic_memory, '_local_vectors', lookup):
        report = evaluate(datasets, semantic_memory.rank_semantic_notes)
        if diagnostics:
            for source, rows in questions.items():
                for target, notes in passages.items():
                    raw_top1 = other_hits = 0
                    for key in keys:
                        index, query = rows[key]
                        start = index // 20 * 20
                        group = notes[start:start + 20]
                        vector = cache[query.strip()]

                        def cosine(note):
                            return math.fsum(a * b for a, b in zip(vector, cache[note['content']]))

                        raw_top1 += max(group, key=cosine)['id'] == index
                        others = [note for note in group if note['id'] != index]
                        other_hits += bool(semantic_memory.rank_semantic_notes(query, others))
                    report['metrics'][f'{source}->{target}'].update(
                        raw_top1=raw_top1, hits_without_source=other_hits)
        return report
