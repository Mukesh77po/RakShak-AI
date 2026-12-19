// DEMO ONLY: records, news headlines, alerts, and all PSP/NPCI/I4C actions are local simulations.
import { messages } from "../i18n.js";

const wait = (ms = 240) => new Promise((resolve) => window.setTimeout(resolve, ms));
const mockDossierDrafts = new Map();
const mockFraudTypes = new Map();

export async function getUser() {
  await wait();
  return {
    name: "Ananya Sharma",
    lang: "en",
    wallet_balance: 28450.75,
    mandates: [
      { mandate_id: "mandate_demo_01", merchant: "StreamPlus", amount: 499, frequency: "monthly", status: "active", payee_vpa: "streamplus@okaxis" },
      { mandate_id: "mandate_demo_02", merchant: "Electricity Board", amount: 1800, frequency: "monthly", status: "active", payee_vpa: "electricity@okhdfcbank" },
    ],
  };
}

export async function getTransactions(limit = 5) {
  await wait();
  return [
    { utr: "UTR2026000001", payee_vpa: "collect-fast@okscam", payee_name: "Unknown QR Merchant", amount: 15000, ts: "2026-12-16T09:42:00+05:30", status: "SUCCESS", category: "fake_qr_collect", is_first_time_payee: true },
    { utr: "UTR2026000002", payee_vpa: "amitv@okaxis", payee_name: "Amit Verma", amount: 12000, ts: "2026-12-15T19:15:00+05:30", status: "SUCCESS", category: "screen_share_scam", is_first_time_payee: true },
    { utr: "UTR2026000003", payee_vpa: "9876543210@okpaytm", payee_name: "Wrong Number Transfer", amount: 5000, ts: "2026-12-15T13:10:00+05:30", status: "SUCCESS", category: "accidental_transfer", is_first_time_payee: true },
    { utr: "UTR2026000004", payee_vpa: "freshmart@okhdfcbank", payee_name: "FreshMart Store", amount: 2400, ts: "2026-12-14T17:32:00+05:30", status: "SUCCESS", category: "merchant_double_debit", is_first_time_payee: false },
    { utr: "UTR2026000005", payee_vpa: "freshmart@okhdfcbank", payee_name: "FreshMart Store", amount: 2400, ts: "2026-12-14T17:30:00+05:30", status: "SUCCESS", category: "merchant_double_debit", is_first_time_payee: false },
  ].slice(0, limit);
}

export async function getMetrics() {
  await wait(100);
  return { sessions: 128, median_ttcf_sec: 64, containment_rate: 0.94, false_positive_rate: 0.03 };
}

export async function sendAgentMessage({ session_id, text, lang }) {
  await wait(650);
  mockFraudTypes.set(session_id, "fake_qr_collect");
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
  const transaction = (await getTransactions(1))[0];
  return buildMockDossier(session_id, transaction);
}

function buildMockDossier(session_id, transaction) {
  const fraudType = mockFraudTypes.get(session_id) || "fake_qr_collect";
  const timestamp = new Date().toISOString();
  const reasonCodes = {
    fake_qr_collect: "MOCK_UPI_QR_COLLECT_FRAUD",
    screen_share_scam: "MOCK_REMOTE_ACCESS_UPI_FRAUD",
    accidental_transfer: "MOCK_WRONG_BENEFICIARY_TRANSFER",
    merchant_double_debit: "MOCK_DUPLICATE_MERCHANT_DEBIT",
  };
  const attachments = [
    { type: "transaction_record", reference: transaction.utr, mock: true },
    { type: "containment_timeline", included: true, mock: true },
  ];
  const dossier = {
    udir_payload: {
      mock: true,
      provider: "MOCK_NPCI_UDIR",
      complaint_type: "UPI_TRANSACTION_DISPUTE",
      fraud_type: fraudType,
      utr: transaction.utr,
      payer_vpa: "ananya@okpaytm",
      payee_vpa: transaction.payee_vpa,
      amount: transaction.amount,
      txn_timestamp: transaction.ts,
      reason_code: reasonCodes[fraudType] || "MOCK_OTHER_UPI_DISPUTE",
      user_declaration: "Draft for user review and confirmation; not submitted.",
      attachments,
    },
    cyber_report: {
      mock: true,
      provider: "MOCK_I4C_1930_CYBERCRIME_REPORT",
      incident_type: fraudType,
      incident_date_time: transaction.ts,
      transaction_utr: transaction.utr,
      suspect_vpa: transaction.payee_vpa,
      amount_lost: transaction.amount,
      narrative: "Mock report narrative prepared for user review.",
      summary_of_actions: [
        { action: "Outgoing transfers frozen (MOCK PSP)", timestamp },
        { action: "Active AutoPay mandates revoked (MOCK PSP)", timestamp },
      ],
      attachments,
    },
    pdf_url: "#mock-dossier",
  };
  mockDossierDrafts.set(session_id, dossier);
  return dossier;
}

export async function selectDossierTransaction(session_id, utr) {
  await wait();
  const transaction = (await getTransactions(25)).find((item) => item.utr === utr);
  if (!transaction) throw new Error("Transaction is not in mock history");
  return buildMockDossier(session_id, transaction);
}

export async function confirmDossier(session_id, utr) {
  await wait(120);
  const draft = mockDossierDrafts.get(session_id);
  if (!draft || draft.udir_payload.utr !== utr) throw new Error("Confirm the UTR currently shown");
  return { confirmed: true, ts: new Date().toISOString() };
}

export async function precheck({ payee_vpa, amount, on_call, urgency_text, lang = "en" }) {
  await wait();
  const reasons = ["first_time_payee"];
  if (on_call) reasons.push("active_call");
  if (Number(amount) > 2000) reasons.push("amount_above_average");
  if (urgency_text?.trim()) reasons.push("urgency_language");
  return {
    // Fixed fixture only; risk assessment belongs to the backend LLM, not this mock.
    risk: "high",
    reasons,
    warn_text: messages[lang]?.mockRiskWarning || messages.en.mockRiskWarning,
    lang,
    payee_vpa,
    amount,
    on_call,
  };
}

const demoBriefings = {
  "en-IN": "Scammers may pose as support staff and send payment links. Never enter your UPI PIN to receive money.",
  "hi-IN": "ठग मदद के नाम पर भुगतान लिंक भेज सकते हैं। पैसे पाने के लिए कभी भी UPI PIN न डालें।",
  "kn-IN": "ವಂಚಕರು ಸಹಾಯದ ಹೆಸರಿನಲ್ಲಿ ಪಾವತಿ ಲಿಂಕ್ ಕಳುಹಿಸಬಹುದು. ಹಣ ಸ್ವೀಕರಿಸಲು UPI PIN ನಮೂದಿಸಬೇಡಿ.",
  "ta-IN": "உதவி செய்வதாகக் கூறி மோசடிக்காரர்கள் பண இணைப்பை அனுப்பலாம். பணம் பெற UPI PIN-ஐ உள்ளிடாதீர்கள்.",
};

export async function generateDailyBriefing(language = "en-IN") {
  await wait(500);
  return {
    language,
    alert_text: demoBriefings[language] || demoBriefings["en-IN"],
    audio_base64: "",
    audio_mime_type: "audio/mpeg",
    headlines: [
      {
        title: "DEMO ONLY · Impersonation and payment-link scam",
        snippet: "Synthetic example for the local demo; this is not a current news report.",
        link: "",
        source: "Mock fixture",
        date: "Demo",
      },
      {
        title: "DEMO ONLY · Fake QR / collect-request scam",
        snippet: "Synthetic example for safety education; no live headlines were fetched.",
        link: "",
        source: "Mock fixture",
        date: "Demo",
      },
    ],
    generated_at: new Date().toISOString(),
    source: "mock",
  };
}

export async function getLatestDailyBriefing() {
  await wait(100);
  return { available: false, briefing: null };
}
