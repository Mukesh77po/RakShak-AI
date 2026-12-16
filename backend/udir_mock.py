"""MOCK NPCI UDIR adapter. Payload generation is illustrative, not a real filing."""

from typing import Any


def build_udir_payload(transaction: dict[str, Any], complaint_type: str) -> dict[str, Any]:
    """Build a redacted, prefilled mock payload suitable for later user review."""
    return {
        "mock": True,
        "provider": "MOCK_NPCI_UDIR",
        "utr": transaction["utr"],
        "complaint_type": complaint_type,
        "transaction_amount": transaction["amount"],
        "transaction_ts": transaction["ts"],
        "beneficiary_vpa": transaction["payee_vpa"],
        "description": "User-reported disputed UPI transaction; verify details before submission.",
    }
