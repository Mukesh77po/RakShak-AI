# RakShak AI backend — Phase 3B

FastAPI API with a Google Gemini tool-calling first-responder, mock risk precheck, and generated review-only dossier. Gemini is the default provider; Groq remains optional. PSP and UDIR/I4C behavior is **MOCK only**; this prototype does not freeze a real account or submit a real complaint.

## Setup and run

Run these commands from `backend/`:

```powershell
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

The default live provider is Google Gemini through its OpenAI-compatible API. Set your Google AI Studio key in `GEMINI_API_KEY`; the default model is the lower-latency `gemini-3.5-flash-lite`. If a Gemini request times out or a model is unavailable, the backend tries `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite`, and then `gemini-2.5-flash-lite` (skipping the selected primary model). Configure `GEMINI_FALLBACK_MODELS` to change that list and `GEMINI_TIMEOUT_SECONDS` (default `20`) to tune the per-model timeout. To use Groq instead, set `LLM_PROVIDER=groq`, `GROQ_API_KEY`, and optionally `GROQ_MODEL`. Never put API keys in the frontend or commit `.env`.

The Gemini Developer API free tier has quotas and only some models are free. Google may use free-tier prompts and responses to improve its products; use synthetic demo data, not real customer or payment information. See Google's [current pricing and data terms](https://ai.google.dev/gemini-api/docs/pricing).

`TRANSCRIPT_RETENTION_MINUTES` defaults to `1440`; the process purges idle in-memory transcripts every 24 hours. Start the API:

```powershell
python -m uvicorn main:app --reload --port 8000
```

Open `http://localhost:8000/docs` to try the API. Without the selected provider key, live LLM endpoints such as `/api/agent/message` and `/api/precheck` return `503`; the frontend mock mode remains available.

## Daily scam briefing (SerpApi + Sarvam)

The dashboard briefing uses `SERPAPI_KEY` to search Google News within the past two months, discards undated or older stories, and sorts the newest results first. `SARVAM_API_KEY` produces a localized two-sentence alert and MP3 voice output. Add both keys to `backend/.env`; keep them backend-only. The frontend language buttons map to `en-IN`, `hi-IN`, `kn-IN`, and `ta-IN`.

- `POST /api/daily-briefing` generates a fresh briefing for the requested language.
- `GET /api/daily-briefing?lang=kn-IN` returns the latest cached briefing, if available.
- The dashboard button generates on demand. The default mock frontend uses synthetic, explicitly labelled sample headlines and browser voice instead.
- Set `DAILY_SCAM_BRIEFING_ENABLED=true` to run the backend's daily cache refresh at **09:30 Asia/Kolkata**. The FastAPI process must remain running; this in-process scheduler is intended for a single worker. For multi-worker/production deployments, use one external scheduler instance.

No alert is fabricated if the search returns no dated headlines from the past 60 days or either provider is unavailable. Results are sorted newest-first. The sources are news snippets, not verified government advisories; users can inspect source links in the UI. No push-notification service is connected.

### Check Gemini configuration

Add the Gemini settings to the actual `backend/.env` file (editing `.env.example` does not configure a running server):

```env
LLM_PROVIDER=gemini
GEMINI_API_KEY=your_private_key
GEMINI_MODEL=gemini-3.5-flash-lite
GEMINI_FALLBACK_MODELS=gemini-3.5-flash-lite,gemini-3.1-flash-lite,gemini-2.5-flash-lite
GEMINI_TIMEOUT_SECONDS=20
```

Restart Uvicorn after editing `.env`. To verify the key is loaded without printing it, run from `backend/`:

```powershell
python -c "import os; from dotenv import load_dotenv; load_dotenv('.env', override=True); print('Gemini key loaded:', bool(os.getenv('GEMINI_API_KEY'))); print('provider:', os.getenv('LLM_PROVIDER','gemini')); print('model:', os.getenv('GEMINI_MODEL','gemini-3.8-flash'))"
```

The backend does not implement `/v1/models`; IDE probes to `http://localhost:8000/v1/models` may return 404 and are separate from outbound Gemini/Groq API calls.

## Tests and live eval

From the repository root:

```powershell
python -m pytest
```

From `backend/`, run the live evaluation for the selected provider:

```powershell
python tests/eval_agent.py
```

The eval prints JSON with `classification_accuracy`, `tool_order_correctness`, `mean_latency_ms`, per-scenario TTCF under 90 seconds, PDF/JSON validity, and per-utterance results. It covers 12 live utterances (3 each in Hindi, Kannada, Tamil, and English; 3 per fraud type). PSP, UDIR, and I4C remain mocked. It also runs a four-scenario scripted end-to-end mock test offline. If the selected provider key is missing, live metrics are skipped while the mock scenarios still run.

## Sample dossier output (illustrative only)

```json
{
  "udir_payload": {
    "mock": true,
    "provider": "MOCK_NPCI_UDIR",
    "complaint_type": "UPI_TRANSACTION_DISPUTE",
    "fraud_type": "fake_qr_collect",
    "utr": "UTR2026000001",
    "payer_vpa": "ramesh.k@okpaytm",
    "payee_vpa": "collect-fast@okscam",
    "amount": 15000,
    "txn_timestamp": "2026-01-01T12:00:00Z",
    "reason_code": "MOCK_UPI_QR_COLLECT_FRAUD",
    "user_declaration": "Draft for user review and confirmation: I am disputing this UPI transaction for the reason shown above.",
    "attachments": [
      {"type": "transaction_record", "reference": "UTR2026000001", "mock": true},
      {"type": "containment_timeline", "included": true, "mock": true}
    ]
  },
  "cyber_report": {
    "mock": true,
    "provider": "MOCK_I4C_1930_CYBERCRIME_REPORT",
    "incident_type": "fake_qr_collect",
    "incident_date_time": "2026-01-01T12:00:00Z",
    "transaction_utr": "UTR2026000001",
    "suspect_vpa": "collect-fast@okscam",
    "amount_lost": 15000,
    "narrative": "The user reports an unexpected debit after scanning a QR code.",
    "summary_of_actions": [
      {"action": "Outgoing transfers frozen (MOCK PSP)", "timestamp": "2026-01-01T12:00:01Z"},
      {"action": "Active AutoPay mandates revoked (MOCK PSP)", "timestamp": "2026-01-01T12:00:02Z"}
    ],
    "attachments": [
      {"type": "transaction_record", "reference": "UTR2026000001", "mock": true},
      {"type": "containment_timeline", "included": true, "mock": true}
    ]
  },
  "pdf_url": "http://localhost:8000/files/0123456789abcdef0123456789abcdef.pdf"
}
```

The actual narrative is generated by the LLM; numeric VPA/account identifiers are redacted before storage. The example is not an official government form.

## Agent and privacy notes

- Prompt text is in `agent_prompts.py`; tools and the confidence gate are in `agent.py`. `llm_client.py` adapts Gemini's OpenAI-compatible function calls (or optional Groq calls) to the agent's internal tool-loop format; structured outputs are validated locally.
- `dossier.py` creates the illustrative UDIR/cybercrime JSON and ReportLab PDF. `risk.py` combines rule-based payment signals with LLM urgency-language scoring; `risk_mock.py` is a synthetic blacklist.
- `/api/precheck` accepts optional additive `lang` and `urgency_text` fields. Member A should send these when available; original request fields remain valid.
- Dossier details are not considered confirmed until the user confirms the current UTR through `/api/dossier/{session_id}/confirm`. Selecting a different fetched transaction through `/select-transaction` rebuilds the mock draft and invalidates earlier confirmation. TTCF ends on confirmation of the current draft.
- Session conversation history is bounded and kept in process memory only. Raw audio is never accepted or persisted; SQLite stores redacted dispute/action metadata and hashed session IDs, not transcripts. Idle transcripts are purged; dossier and TTCF metadata remain.
- The `classify_fraud` tool uses a structured provider call. Freeze/revoke only run above the confidence threshold and only for the active session; containment, transaction lookup, and dossier tools are order-gated.
- PDF footer text is `Prototype - simulated filing`; `/api/sessions/{id}/mark-legit` feeds the demo false-positive metric.
