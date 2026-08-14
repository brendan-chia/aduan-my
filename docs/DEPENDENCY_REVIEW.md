# AduanMY dependency review

Review date: 2026-08-14. This review covers every direct project dependency in `pyproject.toml`,
the build tool, the development tools, and the intentionally relevant resolved transitive
packages visible in `uv.lock`. No dependency was added during final hardening.

All capabilities are local and free to use in this repository. There is no hosted vector database,
hosted LangGraph service, hosted model API, paid retrieval tier, or paid submission integration.
An operator may still incur ordinary local electricity, storage, or model-hosting costs outside this
repository; those costs do not turn AduanMY into a production service.

| Dependency | Resolved review target | Purpose in AduanMY | License | Free / optional paid capability | Still necessary? |
| --- | --- | --- | --- | --- | --- |
| Python | 3.12 | Runtime and standard library | PSF License | Free/open source | Yes |
| `uv` | lockfile tool | Environment, lockfile, and command management | MIT OR Apache-2.0 | Free/open source | Yes for the documented workflow; replaceable by another environment tool only with a documentation decision |
| `pydantic` | 2.x | Domain, application, state, and structured model validation | MIT | Free/open source | Yes |
| `pypdf` | 5.9.0 | Text extraction from text-based PDFs at the ingestion boundary | BSD-3-Clause | Free/open source | Yes for the documented PDF MVP; OCR remains out of scope |
| `fastembed` | 0.8.0 | Local multilingual embedding adapter | Apache-2.0 | Free/open source; local model download/storage required | Yes for dense retrieval and the current evaluation |
| `qdrant-client` | 1.18.0 | Qdrant Local Mode vector index adapter | Apache-2.0 | Free/open source; hosted Qdrant is deliberately excluded | Yes for the current vector-index path |
| `networkx` | 3.6.1 | Transient evidence relationship graph | BSD-3-Clause | Free/open source; no graph service | Yes because the MVP specification requires an explainable evidence graph |
| `httpx` | 0.28.1 | Local Ollama OpenAI-compatible transport | BSD-3-Clause | Free/open source; the Ollama service/model is an opt-in local capability | Yes for the opt-in real-provider smoke path; the default fake path does not need a running provider |
| `langgraph` | 1.2.10 | Explicit bounded workflow, interrupts, and route graph | MIT | Free/open source; hosted LangGraph is excluded | Yes |
| `langgraph-checkpoint-sqlite` | 3.1.1 | Durable local SQLite checkpoints across resume/restart | MIT | Free/local; no hosted persistence | Yes for the requested resume behavior |
| `streamlit` | 1.61.1 | Thin local delivery adapter | Apache-2.0 | Free/open source; Streamlit hosting is not required | Yes for the documented UI demonstration |
| `hatchling` | build backend | Build the `src`-layout wheel | MIT | Free/open source | Yes for the configured build backend |
| `pytest` | 8.x | Deterministic test runner | MIT | Free/open source | Yes for the quality gate |
| `ruff` | 0.16.1 | Lint and format checks | MIT | Free/open source | Yes for the quality gate |
| `mypy` | 1.x | Strict static typing | MIT | Free/open source | Yes for the quality gate |
| `types-networkx` | 3.6.1 stubs | Type checking for the NetworkX adapter | MIT | Free/open source; development-only | Yes while strict mypy covers the evidence graph |

## Required model artifact

`sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` is the configured FastEmbed model
artifact. Its recorded model-card license is Apache-2.0. It is free to download and run locally,
but the first provisioning step needs network access and roughly the documented local storage. The
model is not a legal source and does not determine authority or applicability.

## Resolved transitive packages

Packages such as `langchain-core` and `langsmith` appear in the lockfile as LangGraph dependencies;
the application imports no LangSmith integration and sends no tracing data. Runtime support packages
such as NumPy, ONNX Runtime, tokenizers, and `sqlite-vec` are pulled by the selected local retrieval
or checkpoint stack. They are not new application choices, are not paid services, and remain only
because the selected adapters require them. The lockfile, not an unpinned install, is the source of
the resolved versions.

If a future change removes a current adapter or UI, its direct dependency must be removed in the
same change and this review plus `docs/DECISIONS.md` must be updated. No dependency is approved here
for real-data storage, OCR, web crawling, external messaging, or complaint submission.
