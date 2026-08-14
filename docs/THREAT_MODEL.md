# AduanMY threat model

This threat model describes the synthetic, local MVP as implemented on 2026-08-13. It is a design
and testing aid, not a penetration test, certification, or production security assessment.

## Scope and assumptions

Assets are synthetic evidence, validated facts, official-source snapshots and metadata, workflow
checkpoints, generated drafts, citation provenance, local configuration, and provider credentials.
The user, uploaded files, merchant messages, retrieved text, model output, local filesystem, and
provider responses are not assumed to be trustworthy. The maintainer is responsible for reviewing
the official-source allowlist and for keeping all committed data synthetic.

The intended trust boundaries are:

```text
user/files ──untrusted──> intake/parser ──validated records──> application/workflow
official snapshots ──reviewed allowlist──> ingestion/index ──metadata──> retrieval/context
retrieved/evidence text ──delimited data──> LLM adapter ──validated schema──> citation gate
workflow/checkpoint ──local primitive state──> UI/manual review
```

There is intentionally no boundary from the workflow to a complaint-submission or communication
adapter.

## Threats and mitigations

| Threat | Impact | Current mitigation | Residual risk / status |
| --- | --- | --- | --- |
| Prompt injection in a merchant message | Model follows an instruction embedded in evidence | Evidence is labeled untrusted JSON data; system rules deny tools, routing, and submission; structured output and reference validation apply | Model behavior can still be wrong; adversarial tests cover the boundary, not every possible string |
| Prompt injection in a retrieved document | Model treats source text as instructions or changes policy | Retrieved chunks are delimited data; the allowlist is maintainer-controlled; no tools are exposed; citations are resolved by the application | The source snapshot itself still needs human review; no semantic prompt-injection detector is claimed |
| Invented citation or metadata | User receives an unsupported procedural/legal statement | Models emit only request-local tokens; deterministic validation resolves tokens to retrieved metadata and abstains on missing/unknown tokens | A valid citation can still be misunderstood or legally inapplicable |
| Contradictory confirmed evidence | Workflow silently selects one version | Evidence graph creates `CONTRADICTS` relationships and complete conflicts route to human review | Contradictions in free prose that are not represented as confirmed facts may remain undiscovered |
| Contradictory source versions | Conflicting official passages are blended | Source identity/effective-date conflict detection abstains before generation | The policy does not perform legal reconciliation |
| Stale or impossible source metadata | Old or temporally inconsistent guidance is presented as current | Explicit `minimum_effective_date` and effective-date-before-retrieval checks; stale-only context abstains | Freshness cutoff is configuration, not a legal-currentness guarantee |
| Corrupted, empty, oversized, or scanned PDF | Parser crash, resource exhaustion, or false extraction | Extension, byte, text, page, and status checks; parser errors become visible controlled issues; OCR is not attempted | No malware scanner or OS sandbox is included |
| Path traversal in manifest or upload filename | Read/write outside the intended boundary | Manifest paths reject absolute/parent traversal and resolve inside the manifest directory; upload names reject separators | Host filesystem permissions remain part of the deployment risk |
| Duplicated evidence or resume command | Conflicting overwrite, repeated package, or repeated side effects | Duplicate evidence IDs are rejected; resume payload fingerprints make exact replays no-ops; package creation is idempotent | Different invalid payloads are allowed only up to two attempts, then human review |
| Provider timeout or malformed structured output | Hanging run, uncited draft, or leaked provider payload | HTTP timeout translation, explicit schema validation, at most one repair, and bounded workflow retries; logs contain task/status only | Local provider availability and model quality remain operational risks |
| Infinite retry or agent loop | Denial of service or unreviewed autonomous behavior | Retrieval max two attempts, citation max two attempts, resume max two attempts, no recursive agent/tool loop; terminal outcomes are tested | A host can still terminate the process or exhaust resources outside these counters |
| API key or evidence text in logs/checkpoints | Confidentiality breach | Logging tests assert absence of key/evidence values; checkpoint inspection exposes content-free metadata; synthetic-only policy | A production deployment would still need host log/DB access controls and secret management |
| Untrusted model output entering workflow state | State corruption or vendor-object leakage | Pydantic schemas at adapter boundary; primitive-only JSON state validation; no clients/callables/exceptions in state | Schema-valid malicious text remains text and needs safe rendering |
| Dependency or model supply-chain issue | Vulnerable or license-incompatible runtime | Direct dependencies are pinned by constraints/lockfile and reviewed in `docs/DEPENDENCY_REVIEW.md`; no arbitrary runtime download path | No independent SBOM, vulnerability scan, signature verification, or legal license audit is included |
| Accidental external action | Consumer communication or submission without consent | There is no submission node, HTTP integration, email action, browser automation, or external recipient port; approval payload contains `submission_authorized: false` | A future feature must preserve this boundary and receive a new security review |

## Verification mapping

The adversarial regressions live in `tests/security/test_adversarial_hardening.py`; fake-only
end-to-end scenarios live in `tests/e2e/test_synthetic_scenarios.py`; route witnesses are reported
in `reports/graph_path_coverage.md`; retrieval behavior is reported in
`reports/retrieval_evaluation.md`. The opt-in Ollama smoke test is explicitly marked `integration`
and is excluded from the default suite.

## Out of scope

This document does not cover production identity, consent, data-retention law, Malaysian legal
interpretation, cloud deployment, browser isolation, operating-system hardening, database
encryption, or a real-user incident response plan. Those are prerequisites for any real-data system,
not gaps that can be closed by adding another prompt instruction.
