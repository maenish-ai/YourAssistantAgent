# Arabic question and passage similarity

## Decision

Keep the application's similarity threshold at 0.75 pending representative calibration. MiniLM at 0.75 missed all 393 answer-bearing pairs in this test. The training choice of 0.32 recovered 185 of them but accepted 5 of the 14 pairs with no annotated answer. Its balanced accuracy fell to 37.12% on development data. These results do not support deploying either setting as a general Arabic relevance rule.

## Measurements

A positive prediction means the cosine score meets the threshold. A positive label means the original question and passage pair has at least one annotated answer. Balanced accuracy averages the fraction of positives accepted and the fraction of negatives rejected. Counts are pairs, so multiple rows can share one question.

| Split | Threshold | True positive | False negative | False positive | True negative | Balanced accuracy |
|---|---:|---:|---:|---:|---:|---:|
| Train | 0.75 | 1 | 939 | 2 | 50 | 48.13% |
| Train | 0.32 | 536 | 404 | 21 | 31 | 58.32% |
| Development | 0.75 | 0 | 153 | 0 | 10 | 50.00% |
| Development | 0.32 | 83 | 70 | 8 | 2 | 37.12% |
| Held-out test | 0.75 | 0 | 393 | 0 | 14 | 50.00% |
| Held-out test | 0.32 | 185 | 208 | 5 | 9 | 55.68% |

## Repeatability

The table reports job 152431994012. Repeating the same code in job 152433457552 selected 0.32 again. It accepted 537 positive training pairs and 180 positive held-out pairs, giving balanced accuracies of 58.37% and 55.04%. All baseline counts, development counts and false positive counts stayed the same. Both runs are in the aggregate file. Do not treat these counts as bit-for-bit reproducible. Quantized CPU inference can depend on processor instructions. The two jobs did not record the CPU model, so the cause of the difference is unresolved. Future evaluations record the runner CPU model alongside the counts.

## Protocol and limitations

Use the [pinned MiniLM encoder and CPU dependencies](XQUAD_MEMORY.md). Load the three original QRCD v1.2 splits after checking file hashes and row counts. Supply the full original texts to the tokenizer. Its 128-token limit can omit answer spans. Encode unique texts separately in each split to avoid interactions between quantized batches. Choose the highest threshold maximizing training balanced accuracy on the inclusive grid 0.00 through 1.00 in 0.01 steps. Apply it unchanged to both other splits. The training procedure adjusts no model weights.

There are 174, 25 and 51 distinct questions respectively, with zero exact question overlap. Passages recur across splits. Just seven distinct test questions account for the 14 negative pairs. Answer presence in this specialized collection only approximates usefulness to a reader. The application also limits notes to 300 characters and ranks multiple candidates. The probe evaluates single pairs. Assess both irrelevant and partially relevant notes using independent human judgments before any runtime change.

## Reproduction and attribution

This research probe uses [QRCD v1.2 Task B](https://gitlab.com/bigirqu/quran-qa-2023/-/tree/24bce063cd52087e62e42d0e5cb7abee26aa2845/Task-B/data) for noncommercial evaluation under the [organizers' terms and CC BY-NC-ND 4.0](https://gitlab.com/bigirqu/quran-qa-2023/-/blob/24bce063cd52087e62e42d0e5cb7abee26aa2845/LICENSE). Keep the dataset unchanged. No dataset text, question IDs, answer spans or embeddings are distributed. See the [aggregate counts](qrcd-minilm.json).

In a clean Python 3.12 environment with the XQuAD dependencies installed, run the following from the repository root for permitted noncommercial research.

```sh
PYTHONPATH=src python -m tools.evaluate_minilm --download-public --with-qrcd
```

For offline reproduction replace --download-public with --directory PATH. Provide the verified XQuAD and model files described in the linked protocol plus the original QRCD train, dev and test_gold JSONL files under those three local names without extensions.

[Task B bibliography](https://gitlab.com/bigirqu/quran-qa-2023/-/blob/24bce063cd52087e62e42d0e5cb7abee26aa2845/HowToCite_TaskB.bib)

- Rana Malhas and Tamer Elsayed (2020). AyaTEC: Building a Reusable Verse-Based Test Collection for Arabic Question Answering on the Holy Qur’an.
- Rana Malhas and Tamer Elsayed (2022). Arabic Machine Reading Comprehension on the Holy Qur’an using CL-AraBERT.
- Rana Malhas, Watheq Mansour and Tamer Elsayed (2022). Qur'an QA 2022: Overview of The First Shared Task on Question Answering over the Holy Qur'an.
- Rana Malhas, Watheq Mansour and Tamer Elsayed (2023). Qur’an QA 2023 Shared Task: Overview of Passage Retrieval and Reading Comprehension Tasks over the Holy Qur’an.
