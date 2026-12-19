# RakShak AI backend — Phase 3B

FastAPI API with a Groq tool-calling first-responder, mock risk precheck, and generated review-only dossier. PSP and UDIR/I4C behavior is **MOCK only**; this prototype does not freeze a real account or submit a real complaint.

## Setup and run

Run these commands from `backend/`:

```powershell
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Set your Groq Console key as `GROQ_API_KEY` and optionally override `GROQ_MODEL` in `.env`. The default is `openai/gpt-oss-20b`, which supports tool use on Groq's developer plan. Model access and pricing can change; check Groq Console if a request returns an authorization or model error. `TRANSCRIPT_RETENTION_MINUTES` defaults to `1440`; the process purges idle in-memory transcripts every 24 hours. Start the API:

```powershell
python -m uvicorn main:app --reload --port 8000
```

Open `http://localhost:8000/docs` to try the API. Without `GROQ_API_KEY`, other mock endpoints work, but live LLM endpoints such as `/api/agent/message` and `/api/precheck` return `503`.

## Daily scam briefing (SerpApi + Sarvam)

The dashboard briefing uses `SERPAPI_KEY` to fetch Google News results from the past day and `SARVAM_API_KEY` to produce a localized two-sentence alert and MP3 voice output. Add both keys to `backend/.env`; keep them backend-only. The frontend language buttons map to `en-IN`, `hi-IN`, `kn-IN`, and `ta-IN`.

- `POST /api/daily-briefing` generates a fresh briefing for the requested language.
- `GET /api/daily-briefing?lang=kn-IN` returns the latest cached briefing, if available.
- The dashboard button generates on demand. The default mock frontend uses synthetic, explicitly labelled sample headlines and browser voice instead.
- Set `DAILY_SCAM_BRIEFING_ENABLED=true` to run the backend's daily cache refresh at **09:30 Asia/Kolkata**. The FastAPI process must remain running; this in-process scheduler is intended for a single worker. For multi-worker/production deployments, use one external scheduler instance.

No alert is fabricated if the news search returns no usable headlines or either provider is unavailable. The sources are news snippets, not verified government advisories; users can inspect source links in the UI. No push-notification service is connected.

### Check Groq key/model access

If a live endpoint returns `502`, update an existing `.env` as well as `.env.example`:

```env
GROQ_MODEL=openai/gpt-oss-20b
```

Then restart Uvicorn. This model supports Groq tool use and is available on the developer plan; Groq account limits/pricing still apply. To check whether the key can list the selected model without printing the key, run from `backend/`:

```powershell
python -c "import os; from dotenv import load_dotenv; load_dotenv('.env'); from groq import Groq; model=os.getenv('GROQ_MODEL','openai/gpt-oss-20b'); ids=[item.id for item in Groq(api_key=os.getenv('GROQ_API_KEY')).models.list().data]; print('selected model available:', model in ids)"
```

The backend does not implement `/v1/models`; IDE probes to `http://localhost:8000/v1/models` may return 404 and are separate from Groq's outbound API calls.

## Tests and live eval

From the repository root:

```powershell
python -m pytest
```

From `backend/`, run the live Groq evaluation:

```powershell
python tests/eval_agent.py
```

The eval prints JSON with `classification_accuracy`, `tool_order_correctness`, `mean_latency_ms`, per-scenario TTCF under 90 seconds, PDF/JSON validity, and per-utterance results. It covers 12 live utterances (3 each in Hindi, Kannada, Tamil, and English; 3 per fraud type). PSP, UDIR, and I4C remain mocked. It also runs a four-scenario scripted end-to-end mock test offline. Without `GROQ_API_KEY`, only the live LLM accuracy/latency section is skipped; the mock TTCF/PDF/JSON results still run.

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

- Prompt text is in `agent_prompts.py`; tools and the confidence gate are in `agent.py`. `llm_client.py` adapts Groq tool calls to the agent's internal tool-loop format, uses best-effort JSON-schema output for the GPT-OSS 20B subcalls, and disables parallel calls so actions stay serial.
- `dossier.py` creates the illustrative UDIR/cybercrime JSON and ReportLab PDF. `risk.py` combines rule-based payment signals with LLM urgency-language scoring; `risk_mock.py` is a synthetic blacklist.
- `/api/precheck` accepts optional additive `lang` and `urgency_text` fields. Member A should send these when available; original request fields remain valid.
- Dossier details are not considered confirmed until the user confirms the current UTR through `/api/dossier/{session_id}/confirm`. Selecting a different fetched transaction through `/select-transaction` rebuilds the mock draft and invalidates earlier confirmation. TTCF ends on confirmation of the current draft.
- Session conversation history is bounded and kept in process memory only. Raw audio is never accepted or persisted; SQLite stores redacted dispute/action metadata and hashed session IDs, not transcripts. Idle transcripts are purged; dossier and TTCF metadata remain.
- The `classify_fraud` tool uses a constrained Groq call. Freeze/revoke only run above the confidence threshold and only for the active session; containment, transaction lookup, and dossier tools are order-gated.
- PDF footer text is `Prototype - simulated filing`; `/api/sessions/{id}/mark-legit` feeds the demo false-positive metric.
