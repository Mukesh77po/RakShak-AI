"""MOCK payee-VPA risk list; this is demo data, not a live fraud database."""

MOCK_BLACKLISTED_VPAS = {
    "collect-fast@okscam",
    "urgent-help@okscam",
    "verify-now@fraudmock",
}


def is_mock_flagged(payee_vpa: str) -> bool:
    return payee_vpa.strip().casefold() in MOCK_BLACKLISTED_VPAS
