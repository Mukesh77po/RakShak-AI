# RakShak AI

**A first-response prototype for UPI payment safety.** RakShak helps people pause before a risky payment, describe a suspected scam, verify transaction details, and prepare a reviewable incident draft.

> **Prototype only:** Screenshots and default demo mode use synthetic data and scripted responses. PSP actions, NPCI UDIR/I4C payloads, and submission are simulated. RakShak does not access or freeze real accounts, contact a bank, file a complaint, or recover money.

## Demo preview

| Home | Pre-payment warning |
| --- | --- |
| <img src="docs/screenshots/home-dashboard.png" width="320" alt="RakShak home screen with synthetic transactions and safety snapshot"> | <img src="docs/screenshots/precheck-warning.png" width="320" alt="Mock warning explaining risk signals for a first-time payee payment"> |

| Evidence review | Merchant Soundbox |
| --- | --- |
| <img src="docs/screenshots/dossier-review.png" width="320" alt="User reviewing the transaction UTR, amount, payee, and incident details"> | <img src="docs/screenshots/merchant-soundbox.png" width="320" alt="Soundbox merchant demo with simulated payments and double-debit reporting"> |

**Daily briefing card — mock preview**

<img src="docs/screenshots/daily-scam-briefing.png" width="420" alt="Mock daily scam briefing with English, Hindi, Kannada, and Tamil choices and clearly labelled sample headlines">

## What it demonstrates

- **Before a payment:** A contextual precheck explains signals such as a first-time payee, active call, high amount, and urgency language.
- **Scan before paying:** The laptop camera or a local QR image reads standard UPI payment links, checks the payee VPA against active demo AutoPay mandates, and requires explicit confirm-or-cancel. Sample flagged, normal, and AutoPay-linked QRs are synthetic fixtures; no real payment is sent.
- **After a suspected loss:** A consent-first, multilingual flow accepts voice or typed descriptions in English, Hindi, Kannada, or Tamil.
- **AI-assisted triage (live mode):** Google Gemini interprets the report, classifies incident type and severity, and selects from backend-controlled tools. Gemini is the default provider; Groq remains optional. Structured outputs are validated by the backend.
- **Daily cyber-scam briefing:** In live mode, SerpApi fetches dated Indian cyber/UPI headlines from the past 60 days, sorts newest-first, and Sarvam prepares a two-sentence alert with audio in English, Hindi, Kannada, or Tamil. Mock mode uses clearly labelled sample headlines and browser speech.
- **Evidence stays reviewable:** Transaction details come from the configured data source, not model-generated guesses. Users can hear the UTR read aloud, choose another transaction, and confirm the displayed details.
- **Merchant scenario:** A Soundbox demo simulates incoming payments and double-debit reporting.

**Mock mode does not call Gemini, Groq, SerpApi, or Sarvam.** It uses deterministic local fixtures so the UI can be demonstrated without credentials or a running API. The emergency response, headlines, and action timeline shown in mock mode are scripted.

## Run the demo locally

The quickest option is the frontend's default mock mode; **no model API key or backend is needed**.

In Windows CMD:

```cmd
cd frontend
npm ci
if not exist .env copy .env.example .env
npm run dev -- --port 3001
```

Open <http://localhost:3001>. Confirm `VITE_USE_MOCK=true` in `frontend/.env` for the scripted demo. Restart Vite after changing `.env`.

## Run with the live Gemini backend

In a separate terminal, configure and start the backend:

```cmd
cd backend
python -m pip install -r requirements.txt
if not exist .env copy .env.example .env
notepad .env
```

The default provider is Google Gemini. Set your private Google AI Studio key and model in `backend/.env`:

```env
LLM_PROVIDER=gemini
GEMINI_API_KEY=your_private_key
GEMINI_MODEL=gemini-3.5-flash-lite
GEMINI_FALLBACK_MODELS=gemini-3.5-flash-lite,gemini-3.1-flash-lite,gemini-2.5-flash-lite
GEMINI_TIMEOUT_SECONDS=20
```

For the live daily briefing, also set `SERPAPI_KEY` and `SARVAM_API_KEY` in `backend/.env`. To enable the server's daily cache refresh at **09:30 Asia/Kolkata**, set:

```env
DAILY_SCAM_BRIEFING_ENABLED=true
```

The scheduler runs inside FastAPI and expects one backend worker. The dashboard's **Get Daily Scam Briefing** button works on demand when live mode and both provider keys are configured. Never put provider keys in the frontend or commit/share `.env`. Groq remains optional: set `LLM_PROVIDER=groq` and provide `GROQ_API_KEY` if you want to use it instead.

Start FastAPI:

```cmd
python -m uvicorn main:app --reload --port 8000
```

Then set these values in `frontend/.env`, restart Vite, and open the UI:

```env
VITE_USE_MOCK=false
VITE_API_BASE_URL=http://localhost:8000
```

API documentation is at <http://localhost:8000/docs>; health check: <http://localhost:8000/health>.

## Test

From the repository root:

```cmd
python -m pytest
```

To run the backend evaluation from `backend/`:

```cmd
python tests\eval_agent.py
```

Without the selected provider's key, live-model metrics are skipped while the four mock end-to-end scenarios still run.

## Safety and privacy notes

- Explicit user consent is required before voice input; typed input is also available. Raw audio is not stored by this prototype.
- QR decoding happens in the browser while the scan screen is open; video frames are not uploaded or saved.
- Demo transactions and PSP/UDIR/I4C integrations are synthetic or mocked. A generated report is a draft for review, not a submitted complaint.
- In live mode, the backend validates and limits agent actions. Any production integration would require authorized financial partners, user consent, security review, and operational approval.
- Google AI Studio's free Gemini tier has model/rate limits and may use submitted content to improve Google products. Keep this prototype synthetic; review Google's current [pricing and data terms](https://ai.google.dev/gemini-api/docs/pricing) before sending any personal or financial data.
- Cross-user shared-fraud intelligence is not connected. Daily briefing headlines come from news search snippets and may be incomplete; source links are shown for review and alerts are not official advisories.
- The TTCF figures shown in the app are prototype/demo metrics, not validated real-world performance claims.

## Project structure

```text
frontend/             React + Vite user interface and local mock mode
backend/              FastAPI API, Gemini/Groq agent, SQLite, and mock adapters
docs/screenshots/      README demo screenshots
docs/api-contract.md   API schemas and integration notes
```

## API overview

| Endpoint | Purpose |
| --- | --- |
| `POST /api/precheck` | Explainable pre-payment warning |
| `POST /api/daily-briefing` | Fetch recent headlines and generate a localized Sarvam voice alert |
| `GET /api/daily-briefing?lang=en-IN` | Read the latest scheduled/cached alert for a language |
| `POST /api/agent/message` | Live Gemini (or optional Groq) triage and tool orchestration |
| `POST /api/actions/freeze` and `/api/actions/revoke-mandates` | Simulated containment actions |
| `POST /api/dossier/{session_id}` | Create a review-only incident dossier |
| `POST /api/dossier/{session_id}/select-transaction` | Rebuild draft for a selected UTR |
| `POST /api/dossier/{session_id}/confirm` | Confirm the UTR currently in the draft |
| `GET /files/{dossier_id}.pdf` | Download the generated, clearly labelled mock PDF |
