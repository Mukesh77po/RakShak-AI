"""MOCK PSP bank adapter. Replace these functions with an authorized PSP integration."""


def freeze_outgoing() -> dict[str, str]:
    """MOCK: acknowledge an outgoing-transfer freeze request."""
    return {"status": "frozen", "provider": "MOCK_PSP"}


def revoke_mandates() -> dict[str, str]:
    """MOCK: acknowledge an AutoPay mandate revocation request."""
    return {"status": "revocation_requested", "provider": "MOCK_PSP"}


def attempt_transfer(is_frozen: bool, amount: float) -> dict[str, object]:
    """MOCK: model PSP enforcement; a frozen account blocks subsequent transfers."""
    if is_frozen:
        return {
            "status": "blocked",
            "reason": "outgoing_transfers_frozen",
            "amount": amount,
            "provider": "MOCK_PSP",
        }
    return {"status": "approved", "amount": amount, "provider": "MOCK_PSP"}
