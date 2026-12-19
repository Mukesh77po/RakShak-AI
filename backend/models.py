"""Pydantic request/response models for the shared RakShak API contract."""

from typing import Any, Literal

from pydantic import BaseModel, Field


class Mandate(BaseModel):
    mandate_id: str
    merchant: str
    amount: float
    frequency: str
    status: Literal["active", "revoked"]
    payee_vpa: str | None = None


class UserResponse(BaseModel):
    name: str
    lang: str
    wallet_balance: float
    mandates: list[Mandate]


class Transaction(BaseModel):
    utr: str
    payee_vpa: str
    payee_name: str
    amount: float
    ts: str
    status: str
    category: str
    is_first_time_payee: bool


class AgentMessageRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")
    text: str = Field(min_length=1, max_length=4000)
    lang: Literal["hi", "kn", "ta", "en"]


class ToolCall(BaseModel):
    name: str
    args: dict[str, Any]
    status: str
    ts: str


class AgentMessageResponse(BaseModel):
    reply_text: str
    lang: str
    intent: str
    fraud_type: str | None
    severity: str
    tool_calls: list[ToolCall]
    state: Literal["listening", "triaging", "containing", "filing", "done"]


class DailyBriefingRequest(BaseModel):
    lang: Literal["en-IN", "hi-IN", "kn-IN", "ta-IN"] = "hi-IN"


class DailyScamHeadline(BaseModel):
    title: str
    snippet: str
    link: str
    source: str
    date: str


class DailyBriefingResponse(BaseModel):
    language: Literal["en-IN", "hi-IN", "kn-IN", "ta-IN"]
    alert_text: str
    audio_base64: str
    audio_mime_type: Literal["audio/mpeg"]
    headlines: list[DailyScamHeadline]
    generated_at: str
    source: Literal["serpapi_google_news"]


class LatestDailyBriefingResponse(BaseModel):
    available: bool
    briefing: DailyBriefingResponse | None = None


class SessionRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")


class FreezeResponse(BaseModel):
    frozen: bool
    ts: str


class RevokeMandatesResponse(BaseModel):
    revoked: list[str]
    ts: str


class PrecheckRequest(BaseModel):
    payee_vpa: str
    amount: float = Field(gt=0)
    on_call: bool
    # Optional additive inputs: existing clients can continue using the Phase 1 shape.
    urgency_text: str | None = Field(default=None, max_length=500)
    lang: Literal["hi", "kn", "ta", "en"] | None = None


class PrecheckResponse(BaseModel):
    risk: Literal["low", "medium", "high"]
    reasons: list[str]
    warn_text: str
    lang: str


class DossierResponse(BaseModel):
    udir_payload: dict[str, Any]
    cyber_report: dict[str, Any]
    pdf_url: str


class DossierTransactionRequest(BaseModel):
    utr: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9-]+$")


class DossierConfirmResponse(BaseModel):
    confirmed: bool
    ts: str


class MarkLegitResponse(BaseModel):
    marked_legit: bool
    ts: str


class MetricsResponse(BaseModel):
    sessions: int
    median_ttcf_sec: float
    containment_rate: float
    false_positive_rate: float
