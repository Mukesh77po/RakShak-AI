// DEMO ONLY: all records and all PSP/NPCI/I4C actions here are simulated.
import { messages } from "../i18n.js";

const wait = (ms = 240) => new Promise((resolve) => window.setTimeout(resolve, ms));

export async function getUser() {
  await wait();
  return {
    name: "Ananya Sharma",
    lang: "en",
    wallet_balance: 28450.75,
    mandates: [
      { id: "mandate_demo_01", merchant: "StreamBox", amount: 499, frequency: "Monthly", status: "active" },
      { id: "mandate_demo_02", merchant: "City Power", amount: 1200, frequency: "Monthly", status: "active" },
    ],
  };
}

export async function getTransactions(limit = 5) {
  await wait();
  return [
    { utr: "DEMO847201935", payee_vpa: "freshmart@upi", payee_name: "FreshMart Groceries", amount: 1840, ts: "2026-12-16T09:42:00+05:30", status: "SUCCESS", category: "Shopping", is_first_time_payee: true },
    { utr: "DEMO630128754", payee_vpa: "maya@paytm", payee_name: "Maya Verma", amount: 650, ts: "2026-12-15T19:15:00+05:30", status: "SUCCESS", category: "Transfer", is_first_time_payee: false },
    { utr: "DEMO219473851", payee_vpa: "metro@upi", payee_name: "Metro Recharge", amount: 299, ts: "2026-12-15T13:10:00+05:30", status: "SUCCESS", category: "Travel", is_first_time_payee: false },
    { utr: "DEMO518204679", payee_vpa: "cafe.brew@upi", payee_name: "Brew & Bean Cafe", amount: 480, ts: "2026-12-14T17:32:00+05:30", status: "SUCCESS", category: "Food", is_first_time_payee: false },
    { utr: "DEMO987125430", payee_vpa: "rahul@paytm", payee_name: "Rahul S.", amount: 1200, ts: "2026-12-14T10:05:00+05:30", status: "SUCCESS", category: "Transfer", is_first_time_payee: false },
  ].slice(0, limit);
}

export async function getMetrics() {
  await wait(100);
  return { sessions: 128, median_ttcf_sec: 64, containment_rate: 0.94, false_positive_rate: 0.03 };
}

export async function sendAgentMessage({ session_id, text, lang }) {
  await wait(650);
  const toolTimestamp = new Date().toISOString();
  return {
    reply_text: messages[lang]?.demoResponse || messages.en.demoResponse,
    lang,
    intent: "report_suspicious_payment",
    fraud_type: "fake_qr_collect",
    severity: "high",
    tool_calls: [
      { name: "freeze_transfers", args: { session_id }, status: "done", ts: toolTimestamp },
      { name: "revoke_mandates", args: { session_id }, status: "done", ts: toolTimestamp },
      { name: "fetch_transaction", args: { session_id }, status: "done", ts: toolTimestamp },
      { name: "classify_fraud", args: { fraud_type: "fake_qr_collect", severity: "high" }, status: "done", ts: toolTimestamp },
      { name: "generate_dossier", args: { session_id }, status: "done", ts: toolTimestamp },
    ],
    state: "done",
  };
}

export async function freezePayments({ session_id }) {
  await wait();
  return { frozen: true, ts: new Date().toISOString(), session_id };
}

export async function revokeMandates({ session_id }) {
  await wait();
  return { revoked: ["mandate_demo_01", "mandate_demo_02"], ts: new Date().toISOString(), session_id };
}

export async function createDossier(session_id) {
  await wait();
  return {
    udir_payload: {
      complaint_type: "QR_COLLECT",
      fraud_type: "fake_qr_collect",
      utr: "DEMO847201935",
      amount: 15000,
      payee_vpa: "unknown-demo@upi",
      ts: new Date().toISOString(),
      session_id,
    },
    cyber_report: {
      portal: "1930 / I4C (mock)",
      status: "draft",
      redacted: true,
      evidence: { transaction_utr: "DEMO847201935", evidence_items: ["transaction_metadata", "user_statement"] },
    },
    pdf_url: "#mock-dossier",
    session_id,
  };
}

export async function precheck({ payee_vpa, amount, on_call }) {
  await wait();
  return {
    // Fixed fixture only; risk assessment belongs to the backend LLM, not this mock.
    risk: "high",
    reasons: ["Active call", "High-value first-time payee (demo fixture)"],
    warn_text: "Pause before paying. End the call and verify this recipient independently.",
    lang: "en",
    payee_vpa,
    amount,
    on_call,
  };
}
