# RakShak AI API contract

Shared source of truth for the frontend and backend. Amounts are INR. Timestamps are ISO 8601 UTC strings. All financial-provider behavior in this prototype is mocked; no real PSP, NPCI, or I4C submission occurs.

## Endpoints

### `GET /health`

Local server liveness probe: `{ "ok": true }`.

### `GET /api/user/me`

```json
{
  "name": "Ramesh Kumar",
  "lang": "hi",
  "wallet_balance": 48000,
  "mandates": [
    {
      "mandate_id": "MND-1001",
      "merchant": "Electricity Board",
      "amount": 1800,
      "frequency": "monthly",
      "status": "active",
      "payee_vpa": "electricity@okhdfcbank"
    }
  ]
}
```

`payee_vpa` is a synthetic demo mapping used to check a scanned QR against active AutoPay fixtures; it is not a bank-sourced mandate relationship.

### `GET /api/transactions?limit=N`

Returns an array:

```json
[
  {
    "utr": "UTR2026000001",
    "payee_vpa": "collect-fast@okscam",
    "payee_name": "Unknown QR Merchant",
    "amount": 15000,
    "ts": "2026-01-01T12:00:00Z",
    "status": "success",
    "category": "fake_qr_collect",
    "is_first_time_payee": true
  }
]
```

`limit` is optional (default `10`) and must be from `1` to `100`.

### `POST /api/agent/message`

Request:

```json
{ "session_id": "sess-123", "text": "Mere paise kat gaye", "lang": "hi" }
```

Response:

```json
{
  "reply_text": "मैं आपके खाते को सुरक्षित करने में मदद कर रहा हूँ।",
  "lang": "hi",
  "intent": "report_fraud",
  "fraud_type": "fake_qr_collect",
  "severity": "high",
  "tool_calls": [
    {
      "name": "freeze_transfers",
      "args": { "session_id": "sess-123" },
      "status": "completed",
      "ts": "2026-01-01T12:00:00Z"
    }
  ],
  "state": "containing"
}
```

Session state is one of `listening | triaging | containing | filing | done`. The backend uses Groq tool calling; conversation history is kept in process memory only.

### `POST /api/actions/freeze`

Request: `{ "session_id": "sess-123" }`

Response: `{ "frozen": true, "ts": "2026-01-01T12:00:00Z" }`

### `POST /api/actions/revoke-mandates`

Request: `{ "session_id": "sess-123" }`

Response: `{ "revoked": ["MND-1001"], "ts": "2026-01-01T12:00:00Z" }`

### `POST /api/dossier/{session_id}`

Response:

```json
{
  "udir_payload": {},
  "cyber_report": {},
  "pdf_url": "http://localhost:8000/files/0123456789abcdef0123456789abcdef.pdf"
}
```

The UDIR-shaped payload and 1930/cybercrime.gov.in-aligned incident report are illustrative mock schemas, not official submissions. `POST /api/dossier/{session_id}` is idempotent for a session. Download the generated PDF from the returned absolute URL, served by `/files/{id}.pdf`.

### `POST /api/dossier/{session_id}/select-transaction`

Request: `{ "utr": "UTR2026000002" }`

Selects an exact transaction already present in the mock transaction store and rebuilds the current draft/PDF. A selection invalidates any prior confirmation; no UTR or amount is accepted unless it resolves to fetched mock data.

Response: same shape as `POST /api/dossier/{session_id}`.

### `POST /api/dossier/{session_id}/confirm`

Request: `{ "utr": "UTR2026000002" }`

Records explicit user confirmation only when the UTR matches the current dossier.

Response: `{ "confirmed": true, "ts": "2026-01-01T12:00:00Z" }`

### `POST /api/precheck`

Required request fields: `payee_vpa`, `amount`, `on_call`.

Optional additive request fields: `urgency_text` (up to 500 characters) and `lang` (`hi | kn | ta | en`). Existing clients can omit them; `lang` then defaults to the seeded user's language. `urgency_text` is the user's preceding speech/text to assess urgency language.

Example:

```json
{
  "payee_vpa": "newpayee@okbank",
  "amount": 15000,
  "on_call": true,
  "urgency_text": "Bhaiya jaldi bhejo, call mat kaato",
  "lang": "hi"
}
```

Response: `{ "risk": "high", "reasons": ["first_time_payee", "active_call", "amount_above_average", "urgency_language"], "warn_text": "कॉल पर जल्दी में भुगतान न करें—पहले प्राप्तकर्ता की पुष्टि करें।", "lang": "hi" }`

### `POST /api/daily-briefing`

Fetches India Google News results through SerpApi, filters out undated and older-than-60-day results, sorts the newest first, summarizes them with Sarvam, and generates MP3 audio. This endpoint requires the backend-only `SERPAPI_KEY` and `SARVAM_API_KEY`; no provider key belongs in the frontend.

Request:

```json
{ "lang": "kn-IN" }
```

Supported values are `en-IN`, `hi-IN`, `kn-IN`, and `ta-IN`. The response includes `alert_text`, `audio_base64`, `audio_mime_type`, up to four source `headlines`, `generated_at`, and a provider `source` marker. If no recent headlines are found or a provider is unavailable, the endpoint returns an error instead of inventing a briefing.

### `GET /api/daily-briefing?lang=en-IN`

Returns `{ "available": true, "briefing": { ... } }` when a scheduled or on-demand briefing has been cached for that language; otherwise returns `{ "available": false, "briefing": null }`. Set `DAILY_SCAM_BRIEFING_ENABLED=true` to enable the single-worker 09:30 Asia/Kolkata refresh.

### `POST /api/sessions/{session_id}/mark-legit`

Simulates the user later confirming that a previously frozen payment was legitimate. A freeze event must exist for the session.

Response: `{ "marked_legit": true, "ts": "2026-01-01T12:00:00Z" }`

### `GET /files/{dossier_id}.pdf`

Returns a generated PDF with a containment timeline and the footer `Prototype - simulated filing`.

### `GET /api/metrics`

Response: `{ "sessions": 0, "median_ttcf_sec": 0, "containment_rate": 0, "false_positive_rate": 0 }`

TTCF now ends at `dossier_confirmed` (user verified the current draft details), not merely when the dossier JSON was generated. This remains a simulated draft, not a portal filing.

## Prototype privacy and integration notes

- The client must obtain explicit consent before microphone capture or financial actions. The backend receives transcribed text only, never audio, and does not persist raw utterances.
- Only redacted dispute/action metadata is stored locally. Session action timestamps are recorded in SQLite `session_events` for TTCF measurement; stored session identifiers are SHA-256 digests, and utterance transcripts remain in bounded process memory until the retention purge.
- `psp_mock.py` and `udir_mock.py` are explicitly mock adapters and must be replaced only through authorized integrations.
- `risk_mock.py` contains a tiny synthetic payee blacklist; risk results are prototype warnings, not payment authorization.
- TTCF is measured from the first `agent_open` to the latest valid `dossier_confirmed` event. Correcting the selected UTR invalidates earlier confirmations. Containment rate uses sessions frozen; false-positive rate uses frozen sessions later marked legitimate.
- `/api/precheck` adds optional `urgency_text` and `lang` fields beyond the original shared request shape. Member A should send them when available; existing clients remain valid.
