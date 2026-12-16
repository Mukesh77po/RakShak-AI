# RakShak AI backend — Phase 2B

FastAPI API with an Anthropic tool-calling first-responder. PSP and UDIR/I4C behavior is **MOCK only**; this prototype does not freeze a real account or submit a real complaint.

## Setup and run

Run these commands from `backend/`:

```powershell
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Set `ANTHROPIC_API_KEY` and (optionally) `ANTHROPIC_MODEL` in `.env`, then start the API:

```powershell
python -m uvicorn main:app --reload --port 8000
```

Open `http://localhost:8000/docs` to try the API. Without an API key, other mock endpoints work, but `POST /api/agent/message` returns `503`.

## Tests and live eval

From the repository root:

```powershell
python -m pytest
```

From `backend/`, run the live Anthropic evaluation:

```powershell
python tests/eval_agent.py
```

The eval prints JSON with `classification_accuracy`, `tool_order_correctness`, `mean_latency_ms`, and per-utterance results. It covers 12 utterances (3 each in Hindi, Kannada, Tamil, and English; 3 per fraud type). If `ANTHROPIC_API_KEY` is missing, it prints a `skipped` report with metric values set to `null`.

## Agent and privacy notes

- Prompt text is in `agent_prompts.py`; tools and the confidence gate are in `agent.py`.
- Session conversation history is bounded and kept in process memory only. Raw audio is never accepted or persisted; SQLite stores action/classification metadata and hashed session IDs, not transcripts.
- The `classify_fraud` tool uses a constrained Anthropic call. Freeze/revoke only run above the confidence threshold and only for the active session; containment, transaction lookup, and dossier tools are order-gated.
- The dossier tool is a review-only Phase 3 stub using `udir_mock.py`; it does not create a PDF or submit anything.
