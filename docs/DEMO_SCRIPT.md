# AduanMY final hardening demo

This is a clean-start, fake-only walkthrough. It uses invented identifiers and text, a temporary
SQLite checkpoint file, the deterministic language-model adapter, and a deterministic retrieval
fake. It does not contact Ollama, download an embedding model, send a message, or submit anything.

## Prerequisites

From the repository root:

```text
uv sync
```

## Run the clean-start scenarios

```text
uv run aduanmy demo
```

Expected shape of the output:

```text
PASS refused-refund-success: initial=USER_APPROVAL_REQUIRED; final=COMPLAINT_PACKAGE_READY
PASS non-delivery-resume: initial=NEEDS_EVIDENCE; final=COMPLAINT_PACKAGE_READY
PASS contradictory-refund-review: initial=HUMAN_REVIEW_REQUIRED; final=HUMAN_REVIEW_REQUIRED
PASS clean-start synthetic demo: fake model, temporary SQLite, no submission
```

The three cases are:

1. `refused-refund-success`: a synthetic refund request and merchant refusal are complete. The
   workflow validates the retrieved citation, pauses for explicit approval, and prepares a
   `not_submitted` manual-use package.
2. `non-delivery-resume`: the initial order record lacks confirmed delivery status. The workflow
   interrupts, accepts one additional synthetic status record and confirmed fact, resumes, pauses
   for approval, and then prepares the package.
3. `contradictory-refund-review`: two synthetic merchant responses say `refund approved` and
   `refund refused`. The evidence graph preserves the contradiction and the workflow stops before
   model generation for human review.

The demo checks the same terminal outcomes as the end-to-end suite in
`tests/e2e/test_synthetic_scenarios.py`. It is not a legal conclusion or a prediction of any
tribunal, government, merchant, or consumer outcome.

## Generate graph route coverage

```text
uv run aduanmy graph-coverage
```

This writes `reports/graph_path_coverage.json` and `reports/graph_path_coverage.md`. The report
must show 100% coverage of the compiled graph's declared edges and no invalid witness edges.

## Optional local UI walkthrough

The UI is a separate local delivery adapter. It remains synthetic-data-only and has no send or
submission control. To prepare the reviewed local corpus and start it:

```text
uv run aduanmy-ingest --manifest data/source_manifest/sources.json --output var/retrieval/chunks.jsonl
uv run aduanmy-index --chunks var/retrieval/chunks.jsonl
uv run streamlit run src/aduan_my/ui/streamlit_app.py
```

The index step may download the configured FastEmbed model on first use. That is an opt-in local
retrieval setup step, not part of the clean-start fake-only demo.

## Optional real-provider smoke test

Install and start the configured local Ollama model only if you deliberately want to test that
adapter boundary. Use synthetic values only:

```text
uv run pytest -m integration tests/integration/test_ollama_smoke.py
```

If Ollama is unavailable, the smoke test skips. The default `uv run pytest` command never runs it.
