"""Offline XQuAD passage retrieval. See docs/XQUAD_MEMORY.md for methodology and license."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path

from yaa_lite.agent.memory_retrieval import rank_owner_notes
from yaa_lite.agent.semantic_memory import SemanticMemoryError, rank_semantic_notes

REVISION = '7d30520c717524000f0d9d2f9c10a069acd9d285'
HASHES = {
    'ar': 'abdabd7afed5c635d99cca0f3f0d0c9d9ed0bc77451e963c2e4e0638c29e486d',
    'en': 'e4c57d1c9143aaa1c5d265ba5987a65f4e69528d2a98f29d6e75019b10344f29',
    'es': 'dcbae93ec3a9f4b9e78fd834a171d6f96c1a875e10e15b7530b7e4ef4971e37e',
}


def load(directory):
    datasets = {}
    for language, digest in HASHES.items():
        with (directory / f'xquad.{language}.json').open('rb') as stream:
            raw = stream.read(2_000_001)
        if sha256(raw).hexdigest() != digest:
            raise ValueError(f'Unexpected XQuAD digest for {language}')
        datasets[language] = json.loads(raw)['data']
    return datasets


def aligned(datasets):
    passages, questions = {}, {}
    for lang, articles in datasets.items():
        passages[lang], questions[lang] = [], {}
        for article in articles:
            for paragraph in article['paragraphs']:
                prefix = paragraph['context'][:300]
                index = len(passages[lang])
                passages[lang].append({'id': index, 'content': prefix})
                for qa in paragraph['qas']:
                    query = qa['question']
                    if not query.strip() or len(query) > 300:
                        continue
                    for answer in qa['answers']:
                        start, text = answer['answer_start'], answer['text']
                        if text and start >= 0 and prefix.startswith(text, start):
                            questions[lang][qa['id']] = (index, query)
                            break
    counts = {len(rows) for rows in passages.values()}
    if len(counts) != 1 or not next(iter(counts)) or next(iter(counts)) % 20:
        raise ValueError('Incomplete candidate groups')
    keys = sorted(set.intersection(*(set(rows) for rows in questions.values())))
    if not keys or any(len({rows[key][0] for rows in questions.values()}) != 1 for key in keys):
        raise ValueError('Unaligned evaluation questions')
    return passages, questions, keys


def evaluate(datasets, rank):
    passages, questions, keys = aligned(datasets)
    metrics = {}
    for source, queries in questions.items():
        for target, notes in passages.items():
            top1 = top5 = empty = 0
            reciprocal = 0.0
            for key in keys:
                index, query = queries[key]
                start = index // 20 * 20
                group = notes[start:start + 20]
                ids = [row['id'] for row in rank(query, group, limit=5)]
                if len(ids) > 5 or len(set(ids)) != len(ids) or any(i not in range(start, start + 20) for i in ids):
                    raise ValueError('Invalid ranked IDs')
                empty += not ids
                if index in ids:
                    top1 += ids[0] == index
                    top5 += 1
                    reciprocal += 1 / (1 + ids.index(index))
            metrics[f'{source}->{target}'] = dict(top1=top1, top5=top5, empty=empty,
                                                  mrr_at_5=round(reciprocal / len(keys), 6))
    return dict(protocol='xquad-prefix-v1', revision=REVISION, per_direction=len(keys), metrics=metrics)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--local-embeddings', action='store_true')
    args = parser.parse_args()
    model = os.getenv('YAA_LOCAL_EMBEDDING_MODEL', '').strip()
    if args.local_embeddings and not model:
        parser.error('Configure a trusted offline embedding model first')
    try:
        report = evaluate(load(args.directory), rank_semantic_notes if args.local_embeddings else rank_owner_notes)
    except (ValueError, OSError, SemanticMemoryError) as exc:
        parser.error(str(exc))
    report['engine'] = 'local_embeddings' if args.local_embeddings else 'lexical'
    if args.local_embeddings:
        report['model_name_sha256'] = sha256(model.encode()).hexdigest()
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
