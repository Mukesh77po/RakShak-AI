"""RakShak AI API with a Gemini-first agent and clearly marked mocks."""

import asyncio
import os
import re
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware

from agent import AgentConfigurationError, AgentProviderError, AgentService
from database import Database
from dossier import DossierDetailsMismatch, DossierNotReady, TransactionNotFound
from daily_scam_reminder import (
    DailyBriefingConfigurationError,
    DailyBriefingProviderError,
    DailyBriefingService,
    DailyBriefingUnavailable,
    daily_briefing_schedule,
)
from llm_client import provider_error_summary
from models import (
    AgentMessageRequest,
    AgentMessageResponse,
    DailyBriefingRequest,
    DailyBriefingResponse,
    DossierResponse,
    DossierConfirmResponse,
    DossierTransactionRequest,
    FreezeResponse,
    LatestDailyBriefingResponse,
    MarkLegitResponse,
    MetricsResponse,
    PrecheckRequest,
    PrecheckResponse,
    RevokeMandatesResponse,
    SessionRequest,
    Transaction,
    UserResponse,
)
import psp_mock


def create_app(
    db_path: str | Path | None = None,
    llm_client=None,
    model_name: str | None = None,
    daily_briefing_service: DailyBriefingService | None = None,
) -> FastAPI:
    database = Database(db_path)
    files_dir = (
        Path(db_path).parent / "generated_files"
        if db_path and str(db_path) != ":memory:"
        else Path(__file__).with_name("generated_files")
    )
    agent_service = AgentService(
        database,
        client=llm_client,
        model_name=model_name,
        files_dir=files_dir,
    )
    briefing_service = daily_briefing_service or DailyBriefingService(
        files_dir / "daily_scam_briefings.json"
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        database.initialize(seed=True)
        retention_minutes = max(1, int(os.getenv("TRANSCRIPT_RETENTION_MINUTES", "1440")))
        purge_task = asyncio.create_task(purge_transcripts_nightly(agent_service, retention_minutes))
        briefing_task = None
        if os.getenv("DAILY_SCAM_BRIEFING_ENABLED", "false").strip().lower() == "true":
            briefing_task = asyncio.create_task(
                daily_briefing_schedule(briefing_service, lambda: database.get_user()["lang"])
            )
        try:
            yield
        finally:
            purge_task.cancel()
            with suppress(asyncio.CancelledError):
                await purge_task
            if briefing_task:
                briefing_task.cancel()
                with suppress(asyncio.CancelledError):
                    await briefing_task

    app = FastAPI(
        title="RakShak AI API",
        description="Prototype backend using local seed data and MOCK financial-service adapters.",
        version="0.3.0",
        lifespan=lifespan,
    )
    app.state.database = database
    app.state.agent_service = agent_service
    app.state.daily_briefing_service = briefing_service
    app.state.generated_files = files_dir
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:3001",
            "http://127.0.0.1:3001",
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ],
        allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?$",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/health")
    def health():
        """Simple liveness response for local dev servers and IDE probes."""
        return {"ok": True}

    @app.get("/api/user/me", response_model=UserResponse)
    def get_current_user():
        """Return the one seeded prototype user and their AutoPay mandates."""
        return database.get_user()

    @app.get("/api/transactions", response_model=list[Transaction])
    def get_transactions(limit: Annotated[int, Query(ge=1, le=100)] = 10):
        return database.get_transactions(limit)

    @app.post("/api/agent/message", response_model=AgentMessageResponse)
    def agent_message(body: AgentMessageRequest):
        try:
            return agent_service.handle_message(body)
        except AgentConfigurationError as error:
            raise HTTPException(status_code=503, detail=str(error)) from error
        except AgentProviderError as error:
            raise HTTPException(status_code=502, detail=str(error)) from error
        except Exception as error:
            raise HTTPException(status_code=502, detail="Agent request failed") from error

    @app.post("/api/dossier/{session_id}", response_model=DossierResponse)
    def create_dossier(session_id: str, request: Request):
        if not _valid_session_id(session_id):
            raise HTTPException(status_code=422, detail="Invalid session_id")
        try:
            response = agent_service.create_dossier(session_id)
            artifact = database.get_dossier_for_session(session_id)
            if artifact:
                response["pdf_url"] = str(
                    request.url_for("get_dossier_pdf", dossier_id=artifact["dossier_id"])
                )
            return response
        except DossierNotReady as error:
            raise HTTPException(status_code=409, detail=str(error)) from error
        except AgentConfigurationError as error:
            raise HTTPException(status_code=503, detail=str(error)) from error
        except AgentProviderError as error:
            raise HTTPException(status_code=502, detail=str(error)) from error
        except Exception as error:
            raise HTTPException(status_code=502, detail="Dossier generation failed") from error

    @app.post(
        "/api/dossier/{session_id}/select-transaction",
        response_model=DossierResponse,
    )
    def select_dossier_transaction(
        session_id: str,
        body: DossierTransactionRequest,
        request: Request,
    ):
        if not _valid_session_id(session_id):
            raise HTTPException(status_code=422, detail="Invalid session_id")
        try:
            response = agent_service.select_dossier_transaction(session_id, body.utr)
            artifact = database.get_dossier_for_session(session_id)
            if artifact:
                response["pdf_url"] = str(
                    request.url_for("get_dossier_pdf", dossier_id=artifact["dossier_id"])
                )
            return response
        except DossierNotReady as error:
            raise HTTPException(status_code=409, detail=str(error)) from error
        except TransactionNotFound as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except Exception as error:
            raise HTTPException(status_code=502, detail="Transaction correction failed") from error

    @app.post(
        "/api/dossier/{session_id}/confirm",
        response_model=DossierConfirmResponse,
    )
    def confirm_dossier(session_id: str, body: DossierTransactionRequest):
        if not _valid_session_id(session_id):
            raise HTTPException(status_code=422, detail="Invalid session_id")
        try:
            return agent_service.confirm_dossier(session_id, body.utr)
        except DossierDetailsMismatch as error:
            raise HTTPException(status_code=409, detail=str(error)) from error
        except DossierNotReady as error:
            raise HTTPException(status_code=409, detail=str(error)) from error

    @app.get("/files/{dossier_id}.pdf", name="get_dossier_pdf")
    def get_dossier_pdf(dossier_id: str):
        if not re.fullmatch(r"[0-9a-f]{32}", dossier_id):
            raise HTTPException(status_code=404, detail="Dossier not found")
        file_path = agent_service.dossiers.pdf_path(dossier_id)
        if file_path is None:
            raise HTTPException(status_code=404, detail="Dossier PDF not found")
        return FileResponse(
            file_path,
            media_type="application/pdf",
            filename=f"{dossier_id}.pdf",
        )

    @app.post("/api/precheck", response_model=PrecheckResponse)
    def precheck(body: PrecheckRequest):
        try:
            return agent_service.score_precheck(body)
        except AgentConfigurationError as error:
            raise HTTPException(status_code=503, detail=str(error)) from error
        except Exception as error:
            raise HTTPException(
                status_code=502,
                detail=provider_error_summary(error, agent_service.provider_name.title()),
            ) from error

    @app.get("/api/daily-briefing", response_model=LatestDailyBriefingResponse)
    def latest_daily_briefing(lang: str = Query(default="en-IN", pattern="^(en-IN|hi-IN|kn-IN|ta-IN)$")):
        briefing = briefing_service.latest(lang)
        return {"available": briefing is not None, "briefing": briefing}

    @app.post("/api/daily-briefing", response_model=DailyBriefingResponse)
    def generate_daily_briefing(body: DailyBriefingRequest):
        try:
            return briefing_service.generate(body.lang)
        except DailyBriefingConfigurationError as error:
            raise HTTPException(status_code=503, detail=str(error)) from error
        except DailyBriefingUnavailable as error:
            raise HTTPException(status_code=503, detail=str(error)) from error
        except DailyBriefingProviderError as error:
            raise HTTPException(status_code=502, detail=str(error)) from error
        except Exception as error:
            # Avoid forwarding provider response bodies or credentials to the client.
            raise HTTPException(
                status_code=502, detail="Daily scam briefing is temporarily unavailable"
            ) from error

    @app.post("/api/sessions/{session_id}/mark-legit", response_model=MarkLegitResponse)
    def mark_session_legit(session_id: str):
        if not _valid_session_id(session_id):
            raise HTTPException(status_code=422, detail="Invalid session_id")
        if not database.has_session_action(session_id, "agent_open"):
            raise HTTPException(status_code=404, detail="Agent session not found")
        if not database.has_session_action(session_id, "freeze_outgoing"):
            raise HTTPException(status_code=409, detail="This session has no recorded freeze to mark as legitimate")
        timestamp = database.record_event(
            session_id,
            "user_marked_legit",
            {"user_says_legit": True},
        )
        return {"marked_legit": True, "ts": timestamp}

    @app.get("/api/metrics", response_model=MetricsResponse)
    def get_metrics():
        return database.metrics()

    @app.post("/api/actions/freeze", response_model=FreezeResponse)
    def freeze_transfers(body: SessionRequest):
        session_id = body.session_id
        # MOCK PSP acknowledgment; persist local enforcement so later mock
        # transfer attempts are blocked by psp_mock.attempt_transfer().
        psp_result = psp_mock.freeze_outgoing()
        database.freeze_outgoing()
        timestamp = database.record_event(
            session_id, "freeze_outgoing", {"provider": psp_result["provider"]}
        )
        return {"frozen": True, "ts": timestamp}

    @app.post("/api/actions/revoke-mandates", response_model=RevokeMandatesResponse)
    def revoke_mandates(body: SessionRequest):
        session_id = body.session_id
        psp_result = psp_mock.revoke_mandates()
        revoked = database.revoke_active_mandates()
        timestamp = database.record_event(
            session_id,
            "revoke_mandates",
            {"revoked_mandate_ids": revoked, "provider": psp_result["provider"]},
        )
        return {"revoked": revoked, "ts": timestamp}

    return app


def _valid_session_id(session_id: str) -> bool:
    return bool(session_id) and len(session_id) <= 128 and re.fullmatch(
        r"[A-Za-z0-9_-]+", session_id
    ) is not None


async def purge_transcripts_nightly(agent_service: AgentService, retention_minutes: int) -> None:
    """Purge old RAM-only transcripts every 24 hours; keep SQLite redacted metadata."""
    while True:
        await asyncio.sleep(24 * 60 * 60)
        agent_service.purge_expired_transcripts(retention_minutes)


app = create_app()
