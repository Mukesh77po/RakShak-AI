"""MOCK NPCI UDIR adapter; field names are illustrative and are not official."""

from typing import Any

from privacy import redact_sensitive_text


MOCK_PAYER_VPA = "ramesh.k@okpaytm"

_REASON_CODES = {
    "fake_qr_collect": "MOCK_UPI_QR_COLLECT_FRAUD",
    "screen_share_scam": "MOCK_REMOTE_ACCESS_UPI_FRAUD",
    "accidental_transfer": "MOCK_WRONG_BENEFICIARY_TRANSFER",
    "merchant_double_debit": "MOCK_DUPLICATE_MERCHANT_DEBIT",
    "unknown": "MOCK_OTHER_UPI_DISPUTE",
}


def build_udir_payload(
    transaction: dict[str, Any],
    fraud_type: str,
    payer_vpa: str = MOCK_PAYER_VPA,
) -> dict[str, Any]:
    """Build a prefilled review-only UDIR-shaped payload from fetched mock data."""
    reason_code = _REASON_CODES.get(fraud_type, _REASON_CODES["unknown"])
    return {
        "mock": True,
        "provider": "MOCK_NPCI_UDIR",
        "complaint_type": "UPI_TRANSACTION_DISPUTE",
        "fraud_type": fraud_type,
        "utr": transaction["utr"],
        "payer_vpa": redact_sensitive_text(payer_vpa),
        "payee_vpa": redact_sensitive_text(transaction["payee_vpa"]),
        "amount": transaction["amount"],
        "txn_timestamp": transaction["ts"],
        "reason_code": reason_code,
        "user_declaration": (
            "Draft for user review and confirmation: I am disputing this UPI transaction "
            "for the reason shown above."
        ),
        "attachments": [
            {"type": "transaction_record", "reference": transaction["utr"], "mock": True},
            {"type": "containment_timeline", "included": True, "mock": True},
        ],
    }
