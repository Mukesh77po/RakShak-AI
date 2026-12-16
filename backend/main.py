"""RakShak AI Phase 2B API with a live Anthropic agent and clearly marked mocks."""

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from agent import AgentConfigurationError, AgentProviderError, AgentService
from database import Database
from models import (
    AgentMessageRequest,
    AgentMessageResponse,
    FreezeResponse,
    RevokeMandatesResponse,
    SessionRequest,
    Transaction,
    UserResponse,
)
import psp_mock


def create_app(
    db_path: str | Path | None = None,
    anthropic_client=None,
    model_name: str | None = None,
) -> FastAPI:
    database = Database(db_path)
    agent_service = AgentService(database, client=anthropic_client, model_name=model_name)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        database.initialize(seed=True)
        yield

    app = FastAPI(
        title="RakShak AI API",
        description="Prototype backend using local seed data and MOCK financial-service adapters.",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.state.database = database
    app.state.agent_service = agent_service
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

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


app = create_app()
