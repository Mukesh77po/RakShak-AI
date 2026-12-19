import assert from "node:assert/strict";
import test from "node:test";

import {
  findActiveMandateForPayee,
  isMockFlaggedUpiVpa,
  parseUpiPaymentQr,
} from "../src/upi.js";

test("parses a UPI QR into a safe recipient summary", () => {
  const payment = parseUpiPaymentQr(
    "upi://pay?pa=electricity%40okhdfcbank&pn=Electricity%20Board&am=1800&cu=INR",
  );

  assert.equal(payment.payeeVpa, "electricity@okhdfcbank");
  assert.equal(payment.payeeName, "Electricity Board");
  assert.equal(payment.amount, 1800);
  assert.equal(payment.currency, "INR");
});

test("allows a dynamic QR without an amount", () => {
  const payment = parseUpiPaymentQr("upi://pay?pa=shop%40okaxis&pn=Shop");
  assert.equal(payment.amount, null);
});

test("rejects non-UPI QRs, malformed VPAs, invalid amounts, and non-INR currencies", () => {
  assert.throws(() => parseUpiPaymentQr("https://example.com"), /invalid_qr/);
  assert.throws(() => parseUpiPaymentQr("upi://pay?pa=not-a-vpa"), /invalid_qr/);
  assert.throws(() => parseUpiPaymentQr("upi://pay?pa=shop%40okaxis&am=0"), /invalid_amount/);
  assert.throws(
    () => parseUpiPaymentQr("upi://pay?pa=shop%40okaxis&cu=USD"),
    /unsupported_currency/,
  );
});

test("matches only an active mandate linked to the scanned VPA", () => {
  const mandates = [
    { status: "revoked", payee_vpa: "SHOP@OKAXIS" },
    { status: "active", payee_vpa: "electricity@okhdfcbank", merchant: "Electricity" },
  ];

  assert.equal(
    findActiveMandateForPayee(mandates, "Electricity@OkHdfcBank").merchant,
    "Electricity",
  );
  assert.equal(findActiveMandateForPayee(mandates, "shop@okaxis"), null);
});

test("only labels the seeded synthetic scam fixtures as mock-flagged", () => {
  assert.equal(isMockFlaggedUpiVpa("COLLECT-FAST@OKSCAM"), true);
  assert.equal(isMockFlaggedUpiVpa("freshmart@okhdfcbank"), false);
});
