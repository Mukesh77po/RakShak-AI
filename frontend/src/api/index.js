import * as mock from "./mock.js";

const useMock = import.meta.env.VITE_USE_MOCK !== "false";
const baseUrl = (import.meta.env.VITE_API_BASE_URL || "http://localhost:8000").replace(/\/$/, "");

async function request(path, options = {}) {
  const response = await fetch(`${baseUrl}${path}`, {
    headers: { "Content-Type": "application/json", ...options.headers },
    ...options,
  });
  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = typeof payload?.detail === "string" ? `: ${payload.detail}` : "";
    throw new Error(`API request failed (${response.status})${detail}`);
  }
  return payload;
}

// API mode calls the local FastAPI server; provider-backed features run only when configured there.
export const apiMode = useMock ? "mock" : "api";
export const getUser = () => useMock ? mock.getUser() : request("/api/user/me");
export const getTransactions = (limit = 5) => useMock
  ? mock.getTransactions(limit)
  : request(`/api/transactions?limit=${limit}`);
export const getMetrics = () => useMock ? mock.getMetrics() : request("/api/metrics");
export const sendAgentMessage = (body) => useMock
  ? mock.sendAgentMessage(body)
  : request("/api/agent/message", { method: "POST", body: JSON.stringify(body) });
export const freezePayments = (body) => useMock
  ? mock.freezePayments(body)
  : request("/api/actions/freeze", { method: "POST", body: JSON.stringify(body) });
export const revokeMandates = (body) => useMock
  ? mock.revokeMandates(body)
  : request("/api/actions/revoke-mandates", { method: "POST", body: JSON.stringify(body) });
export const createDossier = (sessionId) => useMock
  ? mock.createDossier(sessionId)
  : request(`/api/dossier/${encodeURIComponent(sessionId)}`, { method: "POST" });
export const selectDossierTransaction = (sessionId, utr) => useMock
  ? mock.selectDossierTransaction(sessionId, utr)
  : request(`/api/dossier/${encodeURIComponent(sessionId)}/select-transaction`, {
    method: "POST", body: JSON.stringify({ utr }),
  });
export const confirmDossier = (sessionId, utr) => useMock
  ? mock.confirmDossier(sessionId, utr)
  : request(`/api/dossier/${encodeURIComponent(sessionId)}/confirm`, {
    method: "POST", body: JSON.stringify({ utr }),
  });
export const precheck = (body) => useMock
  ? mock.precheck(body)
  : request("/api/precheck", { method: "POST", body: JSON.stringify(body) });
export const generateDailyBriefing = (lang) => useMock
  ? mock.generateDailyBriefing(lang)
  : request("/api/daily-briefing", { method: "POST", body: JSON.stringify({ lang }) });
export const getLatestDailyBriefing = (lang) => useMock
  ? mock.getLatestDailyBriefing(lang)
  : request(`/api/daily-briefing?lang=${encodeURIComponent(lang)}`);
