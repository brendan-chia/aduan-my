"""Closed domain taxonomies."""

from enum import StrEnum


class DisputeType(StrEnum):
    NON_DELIVERY = "non_delivery"
    REFUSED_REFUND = "refused_refund"


class CaseStatus(StrEnum):
    INTAKE = "intake"
    AWAITING_EVIDENCE_CONFIRMATION = "awaiting_evidence_confirmation"
    EVIDENCE_CONFIRMED = "evidence_confirmed"
    MISSING_EVIDENCE = "missing_evidence"
    RETRIEVING_GUIDANCE = "retrieving_guidance"
    DRAFTING = "drafting"
    AWAITING_DRAFT_APPROVAL = "awaiting_draft_approval"
    APPROVED_FOR_MANUAL_USE = "approved_for_manual_use"
    REJECTED = "rejected"
    ABSTAINED = "abstained"
    FAILED = "failed"


class EvidenceStatus(StrEnum):
    SUPPLIED = "supplied"
    MISSING = "missing"
    MALFORMED = "malformed"
    AMBIGUOUS = "ambiguous"
    CONTRADICTORY = "contradictory"
    CONFIRMED = "confirmed"


class EvidenceKind(StrEnum):
    ORDER_DOCUMENT = "order_document"
    ORDER_DETAILS = "order_details"
    MERCHANT_CONVERSATION = "merchant_conversation"
    DELIVERY_STATUS = "delivery_status"
    REFUND_REQUEST = "refund_request"
    MERCHANT_RESPONSE = "merchant_response"
    OTHER = "other"


class ClaimType(StrEnum):
    ORDER_REFERENCE = "order_reference"
    PURCHASE_AMOUNT = "purchase_amount"
    ORDER_DATE = "order_date"
    PROMISED_DELIVERY_DATE = "promised_delivery_date"
    DELIVERY_STATUS = "delivery_status"
    REFUND_REQUEST_DATE = "refund_request_date"
    MERCHANT_RESPONSE = "merchant_response"
    REQUESTED_RESOLUTION = "requested_resolution"
    OTHER = "other"


class RouteType(StrEnum):
    MERCHANT_RESOLUTION = "merchant_resolution"
    OFFICIAL_COMPLAINT_INFORMATION = "official_complaint_information"
    TRIBUNAL_INFORMATION = "tribunal_information"
    ABSTAIN = "abstain"
