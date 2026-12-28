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

## Quantized multilingual MiniLM, 2026-12-15

Hosted on Ubuntu x64 with Python 3.12. [Archived metrics](xquad-minilm.json) matched on PR #42 and main b8c033e. Workflow logs expire independently. Input files from [Xenova/paraphrase-multilingual-MiniLM-L12-v2](https://huggingface.co/Xenova/paraphrase-multilingual-MiniLM-L12-v2/tree/2c4055b12046f11709e9df2c122e59ffbdc2f900), converted from the [Sentence Transformers model](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2). The evaluator checks exact sizes and SHA-256 hashes in tools/evaluate_minilm.py before parsing model files. No remote model code is loaded.

Run from the repository root in a fresh virtual environment. Allow 2 GiB of disk space and about 136 MB for model files plus dependencies and public passages.

```bash
python -m pip install -r tools/requirements-xquad.txt
PYTHONPATH=src python -m tools.evaluate_minilm --download-public
```

For offline use replace --download-public with --directory PATH containing the three verified XQuAD files, tokenizer.json and model_quantized.onnx together. Use only the pinned public inputs. The hosted job runs on retrieval changes or manual dispatch. It retains aggregate metrics only.

The isolated process encodes each unique input once with 128-token truncation, batches of 16, attention-masked mean pooling and L2 normalization. ONNX Runtime uses CPU inference with two intra-op threads. The application ranker receives cached vectors in place of the loopback provider. This tests the model and ranking rule independently of provider transport. Dynamic quantization can vary with batch composition and CPU instructions.

Each row contains 536 cases. Raw Top-1 counts correct nearest passages before applying the application's 0.75 similarity threshold. Top-1, Top-5, empty and MRR use the threshold. The last column counts queries returning any of the other 19 passages after removing the source. Other passages can still contain relevant content.

| Query → passage | Raw Top-1 | Top-1 | Top-5 | Empty | MRR@5 | Returned after removal |
|---|---:|---:|---:|---:|---:|---:|
| ar → ar | 451 | 103 | 103 | 432 | 0.192164 | 8 |
| ar → en | 425 | 47 | 47 | 489 | 0.087687 | 2 |
| ar → es | 414 | 51 | 51 | 485 | 0.095149 | 2 |
| en → ar | 448 | 56 | 56 | 478 | 0.104478 | 4 |
| en → en | 486 | 129 | 130 | 401 | 0.241604 | 11 |
| en → es | 479 | 86 | 86 | 449 | 0.160448 | 5 |
| es → ar | 433 | 62 | 63 | 472 | 0.116604 | 4 |
| es → en | 464 | 89 | 90 | 445 | 0.166978 | 7 |
| es → es | 466 | 121 | 121 | 411 | 0.225746 | 8 |

Arabic to Arabic falls from 451 correct nearest passages to 103 retained first hits. Lexical retrieval found 459. Arabic to English shows 425 nearest hits and 47 retained hits against 43 lexical hits. Keep the shipped threshold unchanged pending calibration with separate development and held-out queries, including human-judged no-match examples. This experiment covers neither live generation nor memory consent flows.

## Threshold sensitivity on 2026-12-28

Local CPU run on AMD EPYC 9V74 with the pinned model, 536 questions per direction. Each cell gives top-1 hits / queries returning any candidate after source removal. The latter can include relevant alternatives. Each threshold uses the same cached vectors with an inclusive cutoff and stable ties. The evaluator checks the four aggregate counts at 0.75 against the application ranker and aborts on disagreement. The JSON report also includes top-5 and empty counts for each cutoff.

| Direction | 0.45 | 0.55 | 0.65 | 0.75 |
|---|---:|---:|---:|---:|
| ar → ar | 412 / 300 | 341 / 152 | 229 / 56 | 103 / 8 |
| ar → en | 333 / 200 | 220 / 90 | 133 / 24 | 47 / 2 |
| ar → es | 344 / 234 | 241 / 109 | 139 / 27 | 51 / 2 |
| en → ar | 409 / 262 | 302 / 120 | 176 / 41 | 56 / 4 |
| en → en | 449 / 255 | 391 / 147 | 287 / 60 | 129 / 11 |
| en → es | 441 / 270 | 370 / 148 | 244 / 45 | 86 / 5 |
| es → ar | 390 / 283 | 312 / 144 | 183 / 47 | 62 / 4 |
| es → en | 421 / 261 | 349 / 141 | 241 / 49 | 89 / 7 |
| es → es | 434 / 285 | 371 / 158 | 267 / 56 | 121 / 8 |

Moving Arabic retrieval from 0.75 to 0.55 recovered 238 first hits while 144 more queries returned a passage after source removal. Keep the production setting unchanged until independently judged examples include genuine no-match cases. This probe evaluates retrieval only.
