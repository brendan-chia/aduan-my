# AduanMY limitations

AduanMY is a learning-focused prototype. Passing tests, retrieval metrics, and complete graph
route coverage do not make it production-ready and do not make its output legal advice.

## Product boundary

- Only synthetic e-commerce non-delivery and refused-refund disputes are supported.
- Unsupported dispute types stop at `UNSUPPORTED_DISPUTE`; the workflow does not stretch a claim
  into a supported category.
- The application prepares an editable, manually usable draft/package only. It cannot submit a
  complaint, contact a merchant, send email, call a government service, or communicate with a
  tribunal.
- Approval means that the user approved local packaging. It does not authorize an external action
  and does not imply that the draft is correct or that an outcome is likely.

## Evidence and privacy

- Real names, addresses, phone numbers, payment details, receipts, order IDs, and conversations
  must not be entered. There is no claim of reliable PII detection.
- Local SQLite checkpoints contain workflow state and therefore may contain the synthetic evidence
  text used by a demonstration. Retention, access control, encryption, deletion, backup, and
  multi-user isolation are not a production privacy program.
- Uploads are bounded and parsed through short-lived temporary files, but the repository has no
  operating-system sandbox, malware scanner, quarantine service, or enterprise retention policy.
- Evidence and official-source text are treated as untrusted data for prompt purposes. That does
  not make arbitrary uploaded files safe to open or execute outside the parser boundary.

## Documents and sources

- PDF support is text extraction only. Scanned PDFs, OCR, handwriting, images, audio, email, and
  chat-account ingestion are outside the MVP.
- The allowlisted corpus is small, curated, local, and versioned. It is not comprehensive Malaysian
  consumer-law coverage and may not reflect current guidance.
- Unknown effective dates remain unknown. A configured freshness cutoff can cause abstention, but
  the system does not prove that a source is legally current, applicable, authentic, or complete.
- Retrieval relevance is candidate selection, not authority, legal applicability, eligibility, or
  a predicted result. Contradictory source metadata causes abstention; semantic reconciliation is
  deliberately not attempted.

## Models and output

- Structured output validation, citation-token resolution, bounded repair, and abstention reduce
  common failure modes but do not prove that a model understood a document or expressed a claim
  accurately.
- Every displayed procedural/legal claim from the grounded-answer path must resolve to retrieved
  chunk metadata. A citation proves provenance to the indexed excerpt, not the truth or legal force
  of the claim.
- The deterministic fake is for tests and learning, not for quality benchmarking against a real
  language model. The opt-in Ollama smoke test proves only adapter connectivity and schema
  behavior for one local setup.
- No multilingual quality guarantee is made despite the multilingual embedding model.

## Operations and security

- The application has no authentication, authorization, tenant isolation, rate limiting, abuse
  monitoring, incident response, key rotation service, secure secret manager, or security review.
- The local Ollama API-key field is a compatibility placeholder for a local endpoint. Secrets are
  not allowed in workflow state or logs, but the surrounding host and provider configuration remain
  the operator's responsibility.
- Retry loops are bounded for the implemented workflow, but provider availability, model latency,
  disk failures, dependency vulnerabilities, and malicious local inputs remain operational risks.
- Checkpoint resume is idempotent for the same validated payload fingerprint. It is not a complete
  distributed transaction protocol or a cross-process concurrency guarantee.

Before real Malaysian consumers could use a system based on this prototype, the limitations in
`docs/THREAT_MODEL.md` and the final assessment in `README.md` would need an explicit, independently
reviewed treatment rather than a documentation disclaimer.
