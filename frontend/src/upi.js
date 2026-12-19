const UPI_VPA_PATTERN = /^[A-Za-z0-9._-]{2,128}@[A-Za-z0-9.-]{2,64}$/;
// Keep aligned with backend/risk_mock.py; these are synthetic demo markers only.
const MOCK_FLAGGED_UPI_VPAS = new Set([
  "collect-fast@okscam",
  "urgent-help@okscam",
  "verify-now@fraudmock",
]);

export function parseUpiPaymentQr(rawValue) {
  const value = String(rawValue || "").trim();
  if (!value || value.length > 4096) throw new Error("invalid_qr");

  let url;
  try {
    url = new URL(value);
  } catch {
    throw new Error("invalid_qr");
  }
  if (url.protocol.toLowerCase() !== "upi:" || url.hostname.toLowerCase() !== "pay") {
    throw new Error("invalid_qr");
  }

  const payeeVpa = (url.searchParams.get("pa") || "").trim();
  if (!UPI_VPA_PATTERN.test(payeeVpa)) throw new Error("invalid_qr");

  const currency = (url.searchParams.get("cu") || "INR").toUpperCase();
  if (currency !== "INR") throw new Error("unsupported_currency");

  const amountText = (url.searchParams.get("am") || "").trim();
  let amount = null;
  if (amountText) {
    amount = Number(amountText);
    if (!Number.isFinite(amount) || amount <= 0) throw new Error("invalid_amount");
  }

  return {
    payeeVpa,
    payeeName: (url.searchParams.get("pn") || payeeVpa).trim().slice(0, 100),
    amount,
    currency,
    source: value,
  };
}

export function findActiveMandateForPayee(mandates, payeeVpa) {
  const normalizedVpa = String(payeeVpa || "").trim().toLowerCase();
  if (!normalizedVpa || !Array.isArray(mandates)) return null;
  return mandates.find((mandate) => (
    String(mandate?.status || "").toLowerCase() === "active"
    && String(mandate?.payee_vpa || "").trim().toLowerCase() === normalizedVpa
  )) || null;
}

export function isMockFlaggedUpiVpa(payeeVpa) {
  return MOCK_FLAGGED_UPI_VPAS.has(String(payeeVpa || "").trim().toLowerCase());
}
