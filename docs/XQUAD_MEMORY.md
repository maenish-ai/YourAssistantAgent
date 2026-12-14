# Multilingual passage retrieval on XQuAD

This measures the application's bounded note rankers on public reading-comprehension passages. It is a development comparison. It does not measure private note relevance, answer generation, conversational dialect coverage or the quality of a deployed embedding model.

## Reproduce

Use [XQuAD](https://github.com/google-deepmind/xquad/tree/7d30520c717524000f0d9d2f9c10a069acd9d285) by Mikel Artetxe, Sebastian Ruder and Dani Yogatama, [On the Cross-lingual Transferability of Monolingual Representations](https://arxiv.org/abs/1910.11856), under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). The repository contains no dataset copies. The evaluator verifies each original file against its pinned SHA-256 before parsing.

```bash
data=$(mktemp -d)
for lang in ar en es; do
  gh api -H 'Accept: application/vnd.github.raw+json' "repos/google-deepmind/xquad/contents/xquad.$lang.json?ref=7d30520c717524000f0d9d2f9c10a069acd9d285" >"$data/xquad.$lang.json"
done
PYTHONPATH=src python tools/evaluate_xquad_memory.py "$data"
```

For an explicitly configured trusted offline server, set YAA_LOCAL_EMBEDDING_MODEL and YAA_LOCAL_EMBEDDING_PORT and append --local-embeddings. This sends 4,824 batches to loopback. Check server isolation and resources first. Failures abort the report. Record the model revision, weights hash, runtime and hardware separately. The model name digest alone cannot identify weights.

## Protocol xquad-prefix-v1

In original order split 240 paragraphs into 12 groups of 20. Use each paragraph's first 300 Unicode characters to respect semantic memory limits. Keep the 536 shared question IDs with an exact annotated answer at its original offset in all three prefixes, matching paragraph positions and questions no longer than 300 characters. No answer is supplied to ranking. For each direction rank the 20 candidates in the group containing the annotated paragraph. A hit is the source paragraph's ID. MRR@5 averages reciprocal rank with zero for missing results. Empty counts no returned notes. All cases have a relevant passage. This subset favors answers near the beginning of a paragraph and does not test no-match behavior.

## Lexical results on 2026-12-14

Each row covers 536 queries. Prefix reranking changed only the Arabic to Arabic row compared with 4fbc594. In that row the previous top-1 was 446, top-5 was 505, empty was 8 and MRR@5 was 0.879291. The new rule boosts article variants only among notes already having an exact token match.

| Question → paragraph | Top 1 | Top 5 | Empty | MRR@5 |
|---|---:|---:|---:|---:|
| ar → ar | 459 | 508 | 8 | 0.893688 |
| ar → en | 43 | 46 | 490 | 0.083022 |
| ar → es | 42 | 46 | 490 | 0.08209 |
| en → ar | 42 | 46 | 484 | 0.08209 |
| en → en | 507 | 533 | 0 | 0.968905 |
| en → es | 207 | 255 | 254 | 0.423165 |
| es → ar | 45 | 50 | 481 | 0.088619 |
| es → en | 180 | 256 | 150 | 0.393688 |
| es → es | 495 | 524 | 0 | 0.947015 |

Cross-language Arabic retrieval remains weak. No trusted local model was configured. Model metadata access returned HTTP 403. No model acceptance claim follows from these lexical scores.
