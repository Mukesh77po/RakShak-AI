# RakShak AI

**A vernacular, voice-first UPI fraud first responder.** RakShak helps users and merchants pause risky payments, contain a suspected loss, check transaction evidence, and prepare a dispute draft for review.

> **Prototype notice:** Wallet, PSP, NPCI UDIR, I4C/1930 and submission behavior is simulated. This project does not access or freeze real accounts, contact a bank, submit a police complaint, or recover money.

![RakShak dossier verification screen showing fetched transaction details, UTR read-back, and a disabled simulated submission until confirmation](docs/screenshots/dossier-verification.png)

*Demo UI and transaction data. The draft stays unsubmitted until the user verifies its details.*

## What the demo does

1. **Voice-first emergency help:** The user gives explicit consent, then describes what happened in Hindi, Kannada, Tamil, or English. The browser handles speech input/output; a Groq tool-calling agent classifies the incident and orchestrates the mock actions.
2. **Containment before questions:** For a sufficiently confident incident, the agent freezes outgoing transfers and revokes AutoPay mandates through clearly labelled mock PSP functions.
3. **Evidence review:** It fetches a seeded transaction, classifies the reported fraud, and creates a mock UDIR-shaped payload plus a cybercrime-style report. Users can hear the UTR read back in groups of four, choose another fetched transaction if the match is wrong, and must confirm the current UTR before the simulated filing action is enabled.
4. **Pre-payment warning:** The hybrid rules/LLM precheck evaluates a first-time payee, synthetic VPA risk flag, active-call signal, amount relative to the user's average, and optional urgency text. It returns reason codes and a warning in the selected language.
5. **Merchant demo:** The Soundbox screen simulates incoming payment announcements and reporting a double debit.

The home screen shows the TTCF snapshot. The backend measures TTCF from `agent_open` to explicit dossier-detail confirmation, with a prototype target under 90 seconds. This is a demo metric, not a measured real-world service result.

## Try the four seeded incident scenarios

The SQLite seed data contains examples for:

- Fake QR / collect-request fraud
- Screen-share scam
- Accidental transfer
- Merchant double-debit (two UTRs)

The eval script also runs a scripted end-to-end mock test across all four, checking confirmation, TTCF under 90 seconds, JSON validity, and the generated PDF. The **live LLM classification scores** require a Groq API key; the offline mock E2E does not.

## Run locally

### Backend

From `backend/`:

```powershell
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Set `GROQ_API_KEY` in `.env` to a key from the Groq Console, and optionally set `GROQ_MODEL` to a currently available Groq model with tool-calling support. Then start FastAPI:

```powershell
python -m uvicorn main:app --reload --port 8000
```

API docs: <http://localhost:8000/docs>

### Frontend

From `frontend/`:

```powershell
npm ci
Copy-Item .env.example .env
npm run dev -- --port 3001
```

The frontend defaults to clearly labelled local mock data and needs no LLM key in that mode. To use the FastAPI/Groq backend, set `VITE_USE_MOCK=false` in `frontend/.env` and set `VITE_API_BASE_URL=http://localhost:8000`.

## Test and evaluate

From the repository root:

```powershell
python -m pytest
```

From `backend/`:

```powershell
python tests/eval_agent.py
```

The eval prints a JSON report. With no Groq key, it reports live LLM metrics as skipped and still runs the four scripted mock E2E cases.

## Main API flows

| Endpoint | Purpose |
| --- | --- |
| `GET /api/user/me`, `GET /api/transactions` | Seeded demo user, mandates, and transactions |
| `POST /api/agent/message` | Groq conversation, classification, and ordered tools |
| `POST /api/actions/freeze`, `POST /api/actions/revoke-mandates` | Mock containment actions |
| `POST /api/dossier/{session_id}` | Build or retrieve a review-only dossier |
| `POST /api/dossier/{session_id}/select-transaction` | Rebuild the draft from an exact UTR in mock history |
| `POST /api/dossier/{session_id}/confirm` | Record confirmation of the UTR currently in the draft |
| `GET /files/{dossier_id}.pdf` | Download the generated PDF; footer says “Prototype - simulated filing” |
| `POST /api/precheck` | Hybrid rules/LLM pre-payment risk warning |
| `GET /api/metrics`, `POST /api/sessions/{id}/mark-legit` | TTCF, containment, and simulated false-positive metrics |

The shared schemas and examples are in [`docs/api-contract.md`](docs/api-contract.md). The precheck request keeps its original fields and accepts optional `lang` and `urgency_text` for localized urgency detection.

## Privacy and safety

- The client must get explicit consent before listening or taking action. Raw audio is not stored; bounded transcripts stay in process memory and are purged after the configured idle retention period.
- SQLite keeps redacted action/dispute metadata and hashed session identifiers, not raw transcripts.
- Freeze/revoke tools are confidence-gated and bound to the active session. A dossier can only be confirmed for the UTR currently in its draft.
- Numeric identifiers are redacted where appropriate. The dossier, PDF, blacklist, precheck, and PSP actions are all mock/demo artifacts; review them before any real-world use.

## Repository layout

```text
frontend/             React + Vite prototype UI
backend/              FastAPI API, Groq agent, SQLite, mock adapters
docs/api-contract.md  Shared API contract and mock/integration notes
```
