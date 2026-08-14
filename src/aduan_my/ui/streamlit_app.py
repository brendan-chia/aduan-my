"""Thin Streamlit delivery adapter for the AduanMY synthetic workflow."""

from __future__ import annotations

from collections.abc import Sequence
from html import escape
from typing import Any

from aduan_my.application.evidence_intake import (
    EvidenceInspection,
    ParsedEvidence,
    UploadedEvidence,
)
from aduan_my.application.language_model_schemas import ConfirmedFact, EvidenceText, FactName
from aduan_my.application.streamlit_facade import (
    CaseSnapshot,
    DemoFacade,
    FacadeResponse,
    SessionIdentifiers,
)
from aduan_my.bootstrap import open_streamlit_facade
from aduan_my.config import load_config
from aduan_my.domain.enums import DisputeType
from aduan_my.exceptions import AduanMYError, ConfigurationError


def _streamlit() -> Any:
    """Import Streamlit only at the delivery boundary."""

    import streamlit as st

    return st


def main() -> None:
    """Render the local synthetic-case demonstration."""

    st = _streamlit()
    st.set_page_config(
        page_title="AduanMY · Synthetic dispute lab",
        page_icon="◇",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    _render_notice(st)
    try:
        config = load_config()
    except ConfigurationError:
        st.error(
            "AduanMY could not load its local configuration. Check the documented environment "
            "variables; secrets are never displayed in this interface."
        )
        return

    try:
        with open_streamlit_facade(config=config) as facade:
            _render_sidebar(st, facade)
            snapshot = _snapshot_from_session(st)
            _render_status(st, snapshot)
            _render_screens(st, facade, snapshot)
    except (AduanMYError, OSError):
        st.error(
            "The local demonstration could not open its checkpoint or configured components. "
            "No external message was sent. Check the local setup and retry."
        )


def _render_notice(st: Any) -> None:
    st.title("AduanMY")
    st.caption("A small, inspectable workflow for Malaysian consumer-dispute learning")
    st.warning(
        "SYNTHETIC DATA ONLY · This learning interface is not legal advice. "
        "Do not upload real names, addresses, order IDs, payment records, or conversations."
    )
    st.info(
        "The workflow can prepare an editable manual-use package after explicit approval. "
        "It has no submission, send, merchant-contact, government, or tribunal action."
    )


def _render_sidebar(st: Any, facade: DemoFacade) -> None:
    with st.sidebar:
        st.header("Session")
        st.caption("Thread IDs are local persistence cursors. Case data remains synthetic.")
        active_case_id = st.session_state.get("active_case_id")
        active_thread_id = st.session_state.get("active_thread_id")
        if isinstance(active_case_id, str) and active_case_id:
            st.code(f"case: {active_case_id}")
        if isinstance(active_thread_id, str) and active_thread_id:
            st.code(f"thread: {active_thread_id}")

        resume_thread = st.text_input(
            "Resume a saved thread",
            key="resume_thread_input",
            help="Paste a thread ID from this local synthetic demonstration.",
        )
        if st.button("Load saved session", use_container_width=True):
            if not resume_thread.strip():
                st.error("Enter a thread ID before loading a saved session.")
            else:
                response = facade.load_session(thread_id=resume_thread.strip())
                _remember_response(st, response)
                if response.snapshot is not None:
                    st.rerun()
                if response.error is not None:
                    st.error(response.error.message)

        st.divider()
        st.caption("Local retention")
        st.write(
            "SQLite checkpoints are retained at the configured local path. Uploaded text is "
            "parsed through a short-lived temporary file, then only validated synthetic text "
            "needed by the workflow is checkpointed."
        )
        if st.button("Start another synthetic case", use_container_width=True):
            _reset_active_session(st)
            st.rerun()


def _render_status(st: Any, snapshot: CaseSnapshot | None) -> None:
    error = st.session_state.get("last_facade_error")
    if isinstance(error, str) and error:
        st.error(error)
    if snapshot is None:
        st.info("No active case. Start the synthetic walkthrough in Screen 1.")
        return
    st.subheader("Current workflow status")
    columns = st.columns((1.4, 1.2, 2.4))
    columns[0].metric("Status", snapshot.status_label)
    columns[1].metric("Outcome", snapshot.outcome)
    columns[2].write(f"**Why it stopped / paused**  \n{snapshot.why_stopped}")
    if snapshot.input_needed:
        st.write("**Input needed:** " + ", ".join(snapshot.input_needed))
    if snapshot.system_notice:
        st.warning(snapshot.system_notice)


def _render_screens(st: Any, facade: DemoFacade, snapshot: CaseSnapshot | None) -> None:
    tabs = st.tabs(
        (
            "1 · New synthetic case",
            "2 · Evidence + timeline",
            "3 · Missing-evidence pause",
            "4 · Official guidance + citations",
            "5 · Contradiction graph",
            "6 · Draft + approval",
            "7 · Download package",
            "8 · Retrieval debug",
        )
    )
    with tabs[0]:
        _render_new_case(st, facade, snapshot)
    with tabs[1]:
        _render_evidence(st, snapshot)
    with tabs[2]:
        _render_missing_evidence(st, facade, snapshot)
    with tabs[3]:
        _render_guidance(st, snapshot)
    with tabs[4]:
        _render_graph(st, snapshot)
    with tabs[5]:
        _render_draft(st, facade, snapshot)
    with tabs[6]:
        _render_package(st, snapshot)
    with tabs[7]:
        _render_retrieval_debug(st, snapshot)


def _render_new_case(st: Any, facade: DemoFacade, snapshot: CaseSnapshot | None) -> None:
    st.header("New synthetic case")
    st.write(
        "Choose one supported e-commerce scenario. The quick walkthrough seeds invented evidence "
        "so the workflow can pause at approval and resume to a manual-use package."
    )
    st.checkbox(
        "I understand this screen accepts synthetic information only.",
        key="synthetic_acknowledged",
    )
    dispute_type = st.radio(
        "Supported dispute type",
        options=(DisputeType.NON_DELIVERY, DisputeType.REFUSED_REFUND),
        format_func=_dispute_label,
        horizontal=True,
        key="new_dispute_type",
    )
    use_demo = st.checkbox(
        "Use the complete synthetic walkthrough",
        value=True,
        key="use_synthetic_walkthrough",
        help="This fills only invented evidence and confirmed facts for a repeatable demo.",
    )
    question = st.text_area(
        "Synthetic question",
        value=(
            "What educational guidance applies to this synthetic undelivered order?"
            if dispute_type is DisputeType.NON_DELIVERY
            else "What educational guidance applies to this synthetic refused refund?"
        ),
        key="new_question",
        height=80,
    )
    requested_resolution = st.text_input(
        "Requested resolution (synthetic)",
        value="Delivery or a refund for the synthetic order."
        if dispute_type is DisputeType.NON_DELIVERY
        else "A refund for the synthetic order.",
        key="new_resolution",
    )

    uploaded_files = st.file_uploader(
        "Synthetic evidence uploads",
        accept_multiple_files=True,
        key="new_evidence_uploads",
        help="Supported: text-based PDF, TXT, MD, or Markdown. Scanned PDFs are not supported.",
    )
    inspection = _inspect_files(facade, uploaded_files)
    if uploaded_files:
        _render_inspection(st, inspection)

    if use_demo:
        demo_evidence, demo_facts = _synthetic_walkthrough(dispute_type)
        st.success(
            "Synthetic walkthrough selected. Every value below is invented and is labeled as "
            "synthetic in the resulting package."
        )
        st.code("\n".join(f"{item.evidence_id}: {item.text}" for item in demo_evidence))
    else:
        demo_evidence, demo_facts = (), ()
        evidence_ids = tuple(item.evidence_id for item in inspection.accepted)
        _render_fact_inputs(st, dispute_type, evidence_ids)

    if st.button(
        "Start synthetic workflow",
        type="primary",
        disabled=not bool(st.session_state.get("synthetic_acknowledged", False)),
        use_container_width=True,
    ):
        if not st.session_state.get("synthetic_acknowledged", False):
            st.error("A synthetic-data acknowledgement is required before starting.")
            return
        if use_demo:
            evidence = demo_evidence
            confirmed_facts = demo_facts
        else:
            if inspection.issues:
                st.error("Correct or remove every rejected upload before starting the workflow.")
                return
            evidence = tuple(
                EvidenceText(evidence_id=item.evidence_id, text=item.text)
                for item in inspection.accepted
            )
            confirmed_facts = _confirmed_facts_from_state(st, dispute_type, inspection.accepted)
        if not evidence:
            st.error("Provide at least one synthetic evidence item or use the walkthrough.")
            return
        identifiers = _active_or_new_session(st, facade)
        response = facade.start_case(
            identifiers=identifiers,
            dispute_type=dispute_type,
            question=question,
            requested_resolution=requested_resolution,
            evidence=evidence,
            confirmed_facts=confirmed_facts,
        )
        _remember_response(st, response)
        if response.snapshot is not None:
            st.rerun()
        if response.error is not None:
            st.error(response.error.message)

    if snapshot is not None:
        st.caption(
            "An active case already exists in this Streamlit session. Use the sidebar to start "
            "another synthetic case or load a saved thread."
        )


def _render_evidence(st: Any, snapshot: CaseSnapshot | None) -> None:
    st.header("Evidence upload and extracted timeline")
    if snapshot is None:
        st.info("Start a synthetic case first.")
        return
    if snapshot.evidence:
        st.write("**Supplied evidence (synthetic):**")
        for item in snapshot.evidence:
            with st.expander(f"{item.evidence_id} · {item.status}"):
                st.code(item.text)
    else:
        st.warning("No evidence is currently attached to this case.")
    st.subheader("Proposed extraction")
    if snapshot.extracted_facts:
        st.dataframe(
            [
                {
                    "fact": item.name,
                    "proposed value": item.value,
                    "status": item.status,
                    "evidence IDs": ", ".join(item.evidence_ids),
                }
                for item in snapshot.extracted_facts
            ],
            use_container_width=True,
            hide_index=True,
        )
        st.caption("Proposed extraction is not confirmation; review it against the supplied text.")
    else:
        st.info("The structured extraction stage has not produced a proposed fact yet.")
    st.subheader("Confirmed timeline")
    if snapshot.timeline:
        st.dataframe(
            [
                {
                    "date/time": item.occurred_at,
                    "event": item.description,
                    "evidence IDs": ", ".join(item.evidence_ids),
                }
                for item in snapshot.timeline
            ],
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("No strictly parseable confirmed date claims are present; no date was inferred.")


def _render_missing_evidence(st: Any, facade: DemoFacade, snapshot: CaseSnapshot | None) -> None:
    st.header("Missing-evidence interruption")
    if snapshot is None:
        st.info("Start a synthetic case first.")
        return
    if snapshot.outcome != "NEEDS_EVIDENCE" and snapshot.interrupt_type != "missing_evidence":
        st.info("This case is not currently paused at the missing-evidence boundary.")
        return
    st.warning(snapshot.why_stopped)
    if snapshot.input_needed:
        st.write("The workflow is asking for: " + ", ".join(snapshot.input_needed))
    new_files = st.file_uploader(
        "Additional synthetic evidence",
        accept_multiple_files=True,
        key="missing_evidence_uploads",
    )
    inspection = _inspect_files(facade, new_files)
    if new_files:
        _render_inspection(st, inspection)
    evidence_ids = tuple(item.evidence_id for item in snapshot.evidence)
    evidence_ids += tuple(item.evidence_id for item in inspection.accepted)
    fact_inputs: list[tuple[str, str, str]] = []
    for field in snapshot.input_needed:
        if field == "supplied_evidence":
            continue
        if field not in {item.value for item in FactName}:
            continue
        value = st.text_input(
            f"Synthetic value for {field}",
            value=_default_missing_value(field),
            key=f"missing_value_{field}",
        )
        if evidence_ids:
            evidence_id = st.selectbox(
                f"Evidence item supporting {field}",
                options=evidence_ids,
                key=f"missing_evidence_id_{field}",
            )
        else:
            evidence_id = st.text_input(
                f"Evidence ID for {field}",
                key=f"missing_evidence_id_{field}",
            )
        if value.strip() and evidence_id.strip():
            fact_inputs.append((field, value, evidence_id))

    if st.button("Resume with synthetic evidence", type="primary", use_container_width=True):
        if inspection.issues:
            st.error("Correct or remove every rejected additional upload before resuming.")
            return
        evidence = tuple(
            EvidenceText(evidence_id=item.evidence_id, text=item.text)
            for item in inspection.accepted
        )
        try:
            facts = tuple(
                ConfirmedFact(
                    name=FactName(name),
                    value=value,
                    evidence_ids=(evidence_id,),
                )
                for name, value, evidence_id in fact_inputs
            )
        except ValueError:
            st.error("One synthetic fact name was not supported; no resume was sent.")
            return
        response = facade.resume_missing_evidence(
            thread_id=snapshot.identifiers.thread_id,
            evidence=evidence,
            confirmed_facts=facts,
        )
        _remember_response(st, response)
        if response.snapshot is not None:
            st.rerun()
        if response.error is not None:
            st.error(response.error.message)


def _render_guidance(st: Any, snapshot: CaseSnapshot | None) -> None:
    st.header("Retrieved official guidance and citations")
    st.caption(
        "Only passages returned by the local allowlisted corpus are shown. Metadata is resolved "
        "from indexed chunks, never invented by a language model."
    )
    if snapshot is None:
        st.info("Start a synthetic case first.")
        return
    if not snapshot.retrieved_citations:
        st.warning(snapshot.why_stopped)
        st.info("No official-source result is available for this case.")
        return
    for citation in snapshot.retrieved_citations:
        label = f"{citation.title} · {citation.chunk_id}"
        with st.expander(label, expanded=citation.token is not None):
            if citation.token:
                st.markdown(f"**Citation token:** `{citation.token}`")
            st.markdown(f"**Title:** {citation.title}")
            st.markdown(f"**Official URL:** [{citation.official_url}]({citation.official_url})")
            st.write(f"**Page:** {_unknown(citation.page_number)}")
            st.write(f"**Effective date:** {_unknown(citation.effective_date)}")
            if citation.section_heading:
                st.write(f"**Section:** {citation.section_heading}")
            st.write(f"**Fused retrieval score:** {citation.fused_score:.5f}")
            st.code(citation.excerpt)


def _render_graph(st: Any, snapshot: CaseSnapshot | None) -> None:
    st.header("Evidence contradiction graph")
    st.caption(
        "This is a read-only projection of the application-owned evidence graph. It is separate "
        "from workflow routing and official-source retrieval."
    )
    if snapshot is None:
        st.info("Start a synthetic case first.")
        return
    summary = snapshot.graph.summary
    columns = st.columns(4)
    columns[0].metric("Nodes", summary.node_count)
    columns[1].metric("Edges", summary.edge_count)
    columns[2].metric("Contradictory claims", len(summary.conflicting_claim_ids))
    columns[3].metric("Contradictory statements", len(summary.conflicting_merchant_statement_ids))
    if summary.conflicting_claim_ids or summary.conflicting_merchant_statement_ids:
        st.error(
            "A contradiction is preserved for review. AduanMY does not choose one conflicting "
            "value silently."
        )
    else:
        st.success("No deterministic contradiction was found among the confirmed synthetic facts.")
    if snapshot.graph.nodes or snapshot.graph.edges:
        st.graphviz_chart(_graph_dot(snapshot))
        with st.expander("Graph nodes"):
            st.dataframe(
                [
                    {"node ID": node.node_id, "type": node.node_type}
                    for node in snapshot.graph.nodes
                ],
                use_container_width=True,
                hide_index=True,
            )
        with st.expander("Graph edges and provenance"):
            st.dataframe(
                [
                    {
                        "edge": edge.edge_type,
                        "from": edge.source_node_id,
                        "to": edge.target_node_id,
                        "origin": edge.origin,
                        "evidence IDs": ", ".join(edge.evidence_ids),
                        "rationale": edge.rationale,
                    }
                    for edge in snapshot.graph.edges
                ],
                use_container_width=True,
                hide_index=True,
            )
    else:
        st.info("The graph is empty because no evidence has been confirmed yet.")


def _render_draft(st: Any, facade: DemoFacade, snapshot: CaseSnapshot | None) -> None:
    st.header("Complaint draft and user approval")
    st.caption(
        "The draft is structured, user-editable educational drafting assistance. Approval creates "
        "a local manual-use package only; it does not authorize sending or submission."
    )
    if snapshot is None:
        st.info("Start a synthetic case first.")
        return
    draft = snapshot.draft
    if draft is None:
        st.warning(snapshot.why_stopped)
        return
    st.subheader(draft.subject)
    st.write("**Chronology**")
    for item in draft.chronology:
        st.write(f"- {item}")
    st.write(f"**Issue summary:** {draft.issue_summary}")
    st.write(f"**Requested resolution:** {draft.requested_resolution}")
    st.write(f"**Disclaimer:** {draft.disclaimer}")
    if draft.placeholders:
        st.warning("Placeholders remain: " + ", ".join(draft.placeholders))
    st.subheader("Cited claims")
    for claim in draft.cited_claims:
        st.markdown(f"- {claim.text} · {', '.join(claim.supporting_chunk_ids)}")
    if snapshot.grounded_text:
        with st.expander("Verified grounded information"):
            st.code(snapshot.grounded_text)

    if snapshot.outcome == "USER_APPROVAL_REQUIRED":
        st.warning(snapshot.why_stopped)
        approve, reject = st.columns(2)
        if approve.button("Approve for manual use only", type="primary", use_container_width=True):
            response = facade.resume_approval(
                thread_id=snapshot.identifiers.thread_id,
                decision="approve",
            )
            _remember_response(st, response)
            if response.snapshot is not None:
                st.rerun()
            if response.error is not None:
                st.error(response.error.message)
        if reject.button("Reject draft", use_container_width=True):
            response = facade.resume_approval(
                thread_id=snapshot.identifiers.thread_id,
                decision="reject",
            )
            _remember_response(st, response)
            if response.snapshot is not None:
                st.rerun()
            if response.error is not None:
                st.error(response.error.message)
    elif snapshot.outcome == "COMPLAINT_PACKAGE_READY":
        st.success("Approval recorded. The final artifact remains manual-use only.")


def _render_package(st: Any, snapshot: CaseSnapshot | None) -> None:
    st.header("Final downloadable case package")
    if snapshot is None:
        st.info("Start and explicitly approve a synthetic case first.")
        return
    if snapshot.package_text is None:
        st.info(snapshot.why_stopped)
        return
    st.success("Package ready · submission status: not_submitted")
    st.code(snapshot.package_text)
    st.download_button(
        "Download synthetic manual-use package",
        data=snapshot.package_text,
        file_name=f"{snapshot.identifiers.case_id}-manual-package.txt",
        mime="text/plain",
        use_container_width=True,
    )


def _render_retrieval_debug(st: Any, snapshot: CaseSnapshot | None) -> None:
    st.header("Retrieval debug / evaluation")
    st.caption(
        "This screen shows bounded retrieval diagnostics only. Full model prompts, provider "
        "payloads, API keys, and hidden reasoning are never displayed."
    )
    if snapshot is None:
        st.info("Start a synthetic case first.")
        return
    if not snapshot.retrieval_attempts:
        st.info("Retrieval has not run yet.")
        return
    for attempt in snapshot.retrieval_attempts:
        quality = "sufficient" if attempt.sufficient else "insufficient"
        title = f"Attempt {attempt.attempt} · {quality}"
        with st.expander(title, expanded=attempt.attempt == len(snapshot.retrieval_attempts)):
            st.caption("Bounded retrieval query; this is not a raw generation prompt.")
            st.code(attempt.query)
            columns = st.columns(4)
            columns[0].metric("Sources", len(attempt.results))
            columns[1].metric("Source available", str(attempt.source_available))
            columns[2].metric("Score threshold", str(attempt.score_threshold_met))
            columns[3].metric("Query coverage", f"{attempt.query_coverage:.2%}")
            if attempt.failure_reason:
                st.warning(f"Failure reason: {attempt.failure_reason}")
            if attempt.results:
                st.dataframe(
                    [
                        {
                            "rank": index,
                            "chunk ID": result.chunk_id,
                            "title": result.title,
                            "fused score": result.fused_score,
                            "page": _unknown(result.page_number),
                            "effective date": _unknown(result.effective_date),
                        }
                        for index, result in enumerate(attempt.results, start=1)
                    ],
                    use_container_width=True,
                    hide_index=True,
                )


def _inspect_files(facade: DemoFacade, uploaded_files: Sequence[Any]) -> EvidenceInspection:
    if not uploaded_files:
        return EvidenceInspection(accepted=(), issues=())
    uploads = tuple(
        UploadedEvidence(filename=str(upload.name), content=bytes(upload.getvalue()))
        for upload in uploaded_files
    )
    return facade.inspect_uploads(uploads)


def _render_inspection(st: Any, inspection: EvidenceInspection) -> None:
    for issue in inspection.issues:
        st.error(f"{issue.filename}: {issue.message}")
    for item in inspection.accepted:
        status = item.status.value
        message = f"{item.filename} accepted as {item.evidence_id} ({status})."
        if item.status.value == "PARTIAL_TEXT":
            st.warning(message + " Some pages had no extractable text; review the warning.")
        else:
            st.success(message)
        if item.messages:
            st.caption(" · ".join(item.messages))


def _render_fact_inputs(st: Any, dispute_type: DisputeType, evidence_ids: tuple[str, ...]) -> None:
    st.subheader("Optional confirmed facts")
    st.caption("Leave values blank to demonstrate the missing-evidence interruption.")
    if not evidence_ids:
        st.info("Upload a supported synthetic evidence file before confirming facts.")
        return
    specs = (
        (("delivery_status", "Synthetic delivery status"),)
        if dispute_type is DisputeType.NON_DELIVERY
        else (
            ("refund_request_date", "Synthetic refund-request date"),
            ("merchant_response", "Synthetic merchant response"),
        )
    )
    for name, label in specs:
        st.text_input(label, key=f"fact_value_{name}")
        st.selectbox(
            f"Evidence item for {name}",
            options=evidence_ids,
            key=f"fact_evidence_{name}",
        )


def _confirmed_facts_from_state(
    st: Any,
    dispute_type: DisputeType,
    accepted: Sequence[ParsedEvidence],
) -> tuple[ConfirmedFact, ...]:
    evidence_ids = tuple(item.evidence_id for item in accepted)
    if not evidence_ids:
        return ()
    names = (
        ("delivery_status",)
        if dispute_type is DisputeType.NON_DELIVERY
        else ("refund_request_date", "merchant_response")
    )
    result: list[ConfirmedFact] = []
    for name in names:
        value = str(st.session_state.get(f"fact_value_{name}", "")).strip()
        evidence_id = str(st.session_state.get(f"fact_evidence_{name}", evidence_ids[0]))
        if value:
            result.append(
                ConfirmedFact(
                    name=FactName(name),
                    value=value,
                    evidence_ids=(evidence_id,),
                )
            )
    return tuple(result)


def _synthetic_walkthrough(
    dispute_type: DisputeType,
) -> tuple[tuple[EvidenceText, ...], tuple[ConfirmedFact, ...]]:
    if dispute_type is DisputeType.NON_DELIVERY:
        evidence_id = "synthetic-order-record-001"
        evidence = EvidenceText(
            evidence_id=evidence_id,
            text=(
                "Synthetic order SYN-ORDER-001 was placed on 2026-07-01. The represented "
                "delivery date was 2026-07-08. Synthetic delivery status: not delivered."
            ),
        )
        return (
            (evidence,),
            (
                ConfirmedFact(
                    name=FactName.ORDER_DATE,
                    value="2026-07-01",
                    evidence_ids=(evidence_id,),
                ),
                ConfirmedFact(
                    name=FactName.PROMISED_DELIVERY_DATE,
                    value="2026-07-08",
                    evidence_ids=(evidence_id,),
                ),
                ConfirmedFact(
                    name=FactName.DELIVERY_STATUS,
                    value="not delivered",
                    evidence_ids=(evidence_id,),
                ),
            ),
        )
    evidence_id = "synthetic-refund-record-001"
    evidence = EvidenceText(
        evidence_id=evidence_id,
        text=(
            "Synthetic order SYN-REFUND-001 was delivered as described. A refund was requested "
            "on 2026-07-10. Synthetic merchant response: refund refused."
        ),
    )
    return (
        (evidence,),
        (
            ConfirmedFact(
                name=FactName.REFUND_REQUEST_DATE,
                value="2026-07-10",
                evidence_ids=(evidence_id,),
            ),
            ConfirmedFact(
                name=FactName.MERCHANT_RESPONSE,
                value="refund refused",
                evidence_ids=(evidence_id,),
            ),
        ),
    )


def _active_or_new_session(st: Any, facade: DemoFacade) -> SessionIdentifiers:
    case_id = st.session_state.get("active_case_id")
    thread_id = st.session_state.get("active_thread_id")
    if isinstance(case_id, str) and case_id and isinstance(thread_id, str) and thread_id:
        return SessionIdentifiers(case_id=case_id, thread_id=thread_id)
    identifiers = facade.new_session()
    st.session_state["active_case_id"] = identifiers.case_id
    st.session_state["active_thread_id"] = identifiers.thread_id
    return identifiers


def _remember_response(st: Any, response: FacadeResponse) -> None:
    if response.identifiers is not None:
        st.session_state["active_case_id"] = response.identifiers.case_id
        st.session_state["active_thread_id"] = response.identifiers.thread_id
    if response.snapshot is not None:
        st.session_state["active_snapshot"] = response.snapshot
    if response.error is None:
        st.session_state["last_facade_error"] = None
    else:
        st.session_state["last_facade_error"] = response.error.message


def _snapshot_from_session(st: Any) -> CaseSnapshot | None:
    value = st.session_state.get("active_snapshot")
    return value if isinstance(value, CaseSnapshot) else None


def _reset_active_session(st: Any) -> None:
    for key in (
        "active_case_id",
        "active_thread_id",
        "active_snapshot",
        "last_facade_error",
        "new_evidence_uploads",
        "missing_evidence_uploads",
    ):
        st.session_state.pop(key, None)


def _dispute_label(value: DisputeType) -> str:
    return "Non-delivery" if value is DisputeType.NON_DELIVERY else "Refused refund"


def _default_missing_value(field: str) -> str:
    values = {
        "delivery_status": "not delivered",
        "refund_request_date": "2026-07-10",
        "merchant_response": "refund refused",
    }
    return values.get(field, "")


def _unknown(value: object) -> str:
    return "unknown" if value is None or value == "" else str(value)


def _graph_dot(snapshot: CaseSnapshot) -> str:
    nodes = [
        f'  "{_dot_escape(node.node_id)}" [label="{_dot_escape(node.node_type)}\\n'
        f'{_dot_escape(node.node_id)}"];'
        for node in snapshot.graph.nodes
    ]
    edges = [
        f'  "{_dot_escape(edge.source_node_id)}" -> "{_dot_escape(edge.target_node_id)}" '
        f'[label="{_dot_escape(edge.edge_type)}", color="'
        f'{"#d9534f" if edge.edge_type == "CONTRADICTS" else "#64748b"}"];'
        for edge in snapshot.graph.edges
    ]
    return "digraph Evidence {\n" + "\n".join((*nodes, *edges)) + "\n}"


def _dot_escape(value: str) -> str:
    return escape(value, quote=True).replace("&quot;", '\\"')


if __name__ == "__main__":
    main()
