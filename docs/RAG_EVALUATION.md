# AduanMY retrieval evaluation

The checked-in retrieval evaluation is a synthetic, deterministic regression test for candidate
selection. It is not a legal benchmark and does not measure whether a generated draft is legally
correct.

## Dataset and protocol

- Dataset: `synthetic-retrieval-v1`, 24 questions.
- Languages: eight English, eight Bahasa Melayu, and eight mixed BM-English.
- Styles: direct, paraphrased, merchant-vocabulary, and unanswerable questions.
- Judgments: explicit stable document/chunk IDs in
  `data/evaluation/retrieval_questions.json`; no LLM judge.
- Modes: dense-only, lexical-only BM25, and hybrid reciprocal-rank fusion.
- Hybrid parameters: 20 dense candidates, 20 lexical candidates, final top-k 5, RRF `k=60`.
- Recall and MRR use answerable items; zero-result rate includes unanswerable items.

## Current checked-in result

The full machine-readable result is [`reports/retrieval_evaluation.json`](../reports/retrieval_evaluation.json)
and the rendered result is [`reports/retrieval_evaluation.md`](../reports/retrieval_evaluation.md).
The current hybrid figures are:

| Metric | Result | Regression minimum | Status |
| --- | ---: | ---: | --- |
| Recall@1 | 0.944 | 0.600 | PASS |
| Recall@3 | 1.000 | 0.900 | PASS |
| MRR | 0.972 | 0.700 | PASS |

The fixed corpus is synthetic/curated for learning. High scores show that this small test set is
retrieved well; they do not establish coverage of Malaysian consumer law or production relevance.

## Reproduce it

From a clean environment, ingest the reviewed local snapshots and provision the local model/index:

```text
uv sync
uv run aduanmy-ingest --manifest data/source_manifest/sources.json --output var/retrieval/chunks.jsonl
uv run aduanmy-index --chunks var/retrieval/chunks.jsonl
uv run aduanmy evaluate-retrieval --local-files-only
```

The first index run may download the configured FastEmbed model. `--local-files-only` makes the
evaluation itself fail rather than downloading. The command overwrites the two report artifacts
only after evaluation completes and exits non-zero if a fixed hybrid threshold fails.

## What the evaluation does not prove

- Similarity or rank does not prove official authority, legal applicability, or currentness.
- Unanswerable questions still receive nearest neighbors in dense/vector retrieval; zero-result
  rate is diagnostic, not a complete abstention policy.
- The evaluation does not test OCR, real receipts, real merchant conversations, real user names,
  production load, access control, prompt-injection completeness, or legal advice quality.
- A source with missing effective date remains explicit; the grounded workflow can apply a configured
  freshness cutoff and abstain, but retrieval metrics do not infer a date.

Any corpus, chunking, model, ranker, or threshold change must update the experiment description,
rerun this report, and explain the regression decision in `docs/DECISIONS.md`. Do not silently
replace the baseline with a more favorable test set.
