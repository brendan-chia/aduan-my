# AduanMY graph path coverage

Declared compiled-graph edges: **28**
Edges covered by named witnesses: **28**
Coverage: **100.0%**

This is route/edge coverage, not Python statement coverage. Witness paths are exercised by the offline route and end-to-end tests; no provider or network call is required.

## Edge witnesses

| Source | Target | Witnesses |
| --- | --- | --- |
| `HUMAN_RESEARCH_REQUIRED` | `__end__` | weak_retrieval_exhaustion |
| `HUMAN_REVIEW_REQUIRED` | `__end__` | citation_exhaustion, contradictory_claim_human_review, invalid_approval_resume_exhaustion, invalid_evidence_resume_exhaustion |
| `NEEDS_EVIDENCE` | `await_missing_evidence` | incomplete_non_delivery_resume, invalid_evidence_resume_exhaustion |
| `UNSUPPORTED_DISPUTE` | `__end__` | unsupported_dispute_boundary |
| `USER_APPROVAL_REQUIRED` | `await_user_approval` | citation_regeneration_then_success, incomplete_non_delivery_resume, invalid_approval_resume_exhaustion, successful_refused_refund, weak_retrieval_then_success_and_rejection |
| `USER_REJECTED` | `__end__` | weak_retrieval_then_success_and_rejection |
| `__start__` | `validate_case` | citation_exhaustion, citation_regeneration_then_success, contradictory_claim_human_review, incomplete_non_delivery_resume, invalid_approval_resume_exhaustion, invalid_evidence_resume_exhaustion, successful_refused_refund, unsupported_dispute_boundary, weak_retrieval_exhaustion, weak_retrieval_then_success_and_rejection |
| `await_missing_evidence` | `HUMAN_REVIEW_REQUIRED` | invalid_evidence_resume_exhaustion |
| `await_missing_evidence` | `await_missing_evidence` | invalid_evidence_resume_exhaustion |
| `await_missing_evidence` | `validate_case` | incomplete_non_delivery_resume |
| `await_user_approval` | `HUMAN_REVIEW_REQUIRED` | invalid_approval_resume_exhaustion |
| `await_user_approval` | `USER_REJECTED` | weak_retrieval_then_success_and_rejection |
| `await_user_approval` | `await_user_approval` | invalid_approval_resume_exhaustion |
| `await_user_approval` | `prepare_complaint_package` | citation_regeneration_then_success, incomplete_non_delivery_resume, successful_refused_refund |
| `draft_complaint` | `validate_citations` | citation_exhaustion, citation_regeneration_then_success, incomplete_non_delivery_resume, invalid_approval_resume_exhaustion, successful_refused_refund, weak_retrieval_then_success_and_rejection |
| `extract_facts` | `retrieve_guidance` | citation_exhaustion, citation_regeneration_then_success, incomplete_non_delivery_resume, invalid_approval_resume_exhaustion, successful_refused_refund, weak_retrieval_exhaustion, weak_retrieval_then_success_and_rejection |
| `prepare_complaint_package` | `__end__` | citation_regeneration_then_success, incomplete_non_delivery_resume, successful_refused_refund |
| `retrieve_guidance` | `HUMAN_RESEARCH_REQUIRED` | weak_retrieval_exhaustion |
| `retrieve_guidance` | `draft_complaint` | citation_exhaustion, citation_regeneration_then_success, incomplete_non_delivery_resume, invalid_approval_resume_exhaustion, successful_refused_refund, weak_retrieval_then_success_and_rejection |
| `retrieve_guidance` | `rewrite_query` | weak_retrieval_exhaustion, weak_retrieval_then_success_and_rejection |
| `rewrite_query` | `retrieve_guidance` | weak_retrieval_exhaustion, weak_retrieval_then_success_and_rejection |
| `validate_case` | `HUMAN_REVIEW_REQUIRED` | contradictory_claim_human_review |
| `validate_case` | `NEEDS_EVIDENCE` | incomplete_non_delivery_resume, invalid_evidence_resume_exhaustion |
| `validate_case` | `UNSUPPORTED_DISPUTE` | unsupported_dispute_boundary |
| `validate_case` | `extract_facts` | citation_exhaustion, citation_regeneration_then_success, incomplete_non_delivery_resume, invalid_approval_resume_exhaustion, successful_refused_refund, weak_retrieval_exhaustion, weak_retrieval_then_success_and_rejection |
| `validate_citations` | `HUMAN_REVIEW_REQUIRED` | citation_exhaustion |
| `validate_citations` | `USER_APPROVAL_REQUIRED` | citation_regeneration_then_success, incomplete_non_delivery_resume, invalid_approval_resume_exhaustion, successful_refused_refund, weak_retrieval_then_success_and_rejection |
| `validate_citations` | `draft_complaint` | citation_exhaustion, citation_regeneration_then_success |

A report with less than 100% coverage or any invalid witness edge fails the CLI gate.
