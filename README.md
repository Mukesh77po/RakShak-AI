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

## What it demonstrates

- **Before a payment:** A contextual precheck explains signals such as a first-time payee, active call, high amount, and urgency language.
- **After a suspected loss:** A consent-first, multilingual flow accepts voice or typed descriptions in English, Hindi, Kannada, or Tamil.
- **AI-assisted triage (live mode):** A Groq model interprets the report, classifies incident type and severity, and selects from backend-controlled tools. Structured outputs are used for classification and precheck results.
- **Evidence stays reviewable:** Transaction details come from the configured data source, not model-generated guesses. Users can hear the UTR read aloud, choose another transaction, and confirm the displayed details.
- **Merchant scenario:** A Soundbox demo simulates incoming payments and double-debit reporting.

**Mock mode does not call Groq.** It uses deterministic local fixtures so the UI can be demonstrated without credentials or a running API. The emergency response and action timeline shown in mock mode are scripted.

## Run the demo locally

The quickest option is the frontend's default mock mode; **no Groq key or backend is needed**.

In Windows CMD:

```cmd
cd frontend
npm ci
if not exist .env copy .env.example .env
npm run dev -- --port 3001
```

Open <http://localhost:3001>. Confirm `VITE_USE_MOCK=true` in `frontend/.env` for the scripted demo. Restart Vite after changing `.env`.

## Run with the live Groq backend

In a separate terminal, configure and start the backend:

```cmd
cd backend
python -m pip install -r requirements.txt
if not exist .env copy .env.example .env
notepad .env
```

Set `GROQ_API_KEY` to your private Groq key and select a model available to your account, for example:

```env
GROQ_MODEL=openai/gpt-oss-20b
```

Do not commit or share `.env`. Start FastAPI:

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

Without a Groq key, live-model metrics are skipped while the four mock end-to-end scenarios still run.

## Safety and privacy notes

- Explicit user consent is required before voice input; typed input is also available. Raw audio is not stored by this prototype.
- Demo transactions and PSP/UDIR/I4C integrations are synthetic or mocked. A generated report is a draft for review, not a submitted complaint.
- In live mode, the backend validates and limits agent actions. Any production integration would require authorized financial partners, user consent, security review, and operational approval.
- The TTCF figures shown in the app are prototype/demo metrics, not validated real-world performance claims.

## Project structure

```text
frontend/             React + Vite user interface and local mock mode
backend/              FastAPI API, Groq agent, SQLite, and mock adapters
docs/screenshots/      README demo screenshots
docs/api-contract.md   API schemas and integration notes
```

## API overview

| Endpoint | Purpose |
| --- | --- |
| `POST /api/precheck` | Explainable pre-payment warning |
| `POST /api/agent/message` | Live Groq triage and tool orchestration |
| `POST /api/actions/freeze` and `/api/actions/revoke-mandates` | Simulated containment actions |
| `POST /api/dossier/{session_id}` | Create a review-only incident dossier |
| `POST /api/dossier/{session_id}/select-transaction` | Rebuild draft for a selected UTR |
| `POST /api/dossier/{session_id}/confirm` | Confirm the UTR currently in the draft |
| `GET /files/{dossier_id}.pdf` | Download the generated, clearly labelled mock PDF |
