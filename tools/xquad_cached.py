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
                    sweep = {cutoff: dict(top1=0, top5=0, empty=0, hits_without_source=0)
                             for cutoff in (0.45, 0.55, 0.65, 0.75)}
                    for key in keys:
                        index, query = rows[key]
                        start = index // 20 * 20
                        group = notes[start:start + 20]
                        vector = cache[query.strip()]

                        def cosine(note):
                            return math.fsum(a * b for a, b in zip(vector, cache[note['content']]))

                        # Stable sorting preserves the application's input-order tie break.
                        ranked = sorted(((cosine(note), note['id']) for note in group if note['content']),
                                        key=lambda pair: -pair[0])
                        raw_top1 += ranked[0][1] == index
                        for cutoff, counts in sweep.items():
                            accepted = [uid for score, uid in ranked if score >= cutoff]
                            counts['top1'] += accepted[:1] == [index]
                            counts['top5'] += index in accepted[:5]
                            counts['empty'] += not accepted
                            counts['hits_without_source'] += any(uid != index for uid in accepted)
                        others = [note for note in group if note['id'] != index]
                        other_hits += bool(semantic_memory.rank_semantic_notes(query, others))
                    metrics = report['metrics'][f'{source}->{target}']
                    metrics.update(raw_top1=raw_top1, hits_without_source=other_hits)
                    if any(metrics[name] != count for name, count in sweep[0.75].items()):
                        raise ValueError('Threshold diagnostics diverged from production ranking')
                    metrics['thresholds'] = {str(cutoff): counts for cutoff, counts in sweep.items()}
        return report
