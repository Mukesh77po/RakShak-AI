# RakShak AI API contract

Shared source of truth for the frontend and backend. Amounts are INR. Timestamps are ISO 8601 UTC strings. All financial-provider behavior in this prototype is mocked; no real PSP, NPCI, or I4C submission occurs.

## Endpoints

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
      "status": "active"
    }
  ]
}
```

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
  "reply_text": "I can help secure your account.",
  "lang": "hi",
  "intent": "report_fraud",
  "fraud_type": "fake_qr_collect",
  "severity": "high",
  "tool_calls": [
    { "name": "freeze_outgoing", "args": {}, "status": "complete", "ts": "2026-01-01T12:00:00Z" }
  ],
  "state": "containing"
}
```

Session state is one of `listening | triaging | containing | filing | done`. Agent/LLM functionality is not part of backend Phase 1B.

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
  "pdf_url": "mock://dossier/session-id.pdf"
}
```

### `POST /api/precheck`

Request: `{ "payee_vpa": "newpayee@okbank", "amount": 15000, "on_call": true }`

Response: `{ "risk": "high", "reasons": [], "warn_text": "Please verify this payment.", "lang": "hi" }`

### `GET /api/metrics`

Response: `{ "sessions": 0, "median_ttcf_sec": 0, "containment_rate": 0, "false_positive_rate": 0 }`

## Prototype privacy and integration notes

- The consent interaction belongs in the client before microphone capture or actions. This backend does not receive or persist audio or raw utterances.
- Only dispute/action metadata is stored locally. Session action timestamps are recorded in SQLite `session_events` for TTCF measurement.
- `psp_mock.py` and `udir_mock.py` are explicitly mock adapters and must be replaced only through authorized integrations.
- Phase 1B implements `/api/user/me`, `/api/transactions`, `/api/actions/freeze`, and `/api/actions/revoke-mandates`. The remaining contract endpoints are reserved for later phases.
