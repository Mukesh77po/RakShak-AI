"""Provider-backed, in-memory conversational tool orchestrator for RakShak."""

import json
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from threading import Lock
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from agent_prompts import CLASSIFIER_SYSTEM_PROMPT, SYSTEM_PROMPT
from database import Database, utc_now
from dossier import DossierDetailsMismatch, DossierNotReady, DossierService, TransactionNotFound
from llm_client import GeminiLLMClient, GroqLLMClient, provider_error_summary
import psp_mock
from privacy import redact_sensitive_data
from risk import score_precheck


CONFIDENCE_THRESHOLD = 0.80
MAX_TOOL_ROUNDS = 8
MAX_TOOL_CALLS = 16
MAX_HISTORY_TURNS = 8

_LANGUAGE_NAMES = {
    "hi": "Hindi",
    "kn": "Kannada",
    "ta": "Tamil",
    "en": "English",
}

_FRAUD_TYPES = (
    "fake_qr_collect",
    "screen_share_scam",
    "accidental_transfer",
    "merchant_double_debit",
    "unknown",
)

AGENT_TOOLS: list[dict[str, Any]] = [
    {
        "name": "classify_fraud",
        "description": (
            "Use the AI fraud classifier on the user's evidence before containment "
            "when a suspicious payment or money loss is reported."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"evidence": {"type": "string", "description": "Relevant user-reported evidence"}},
            "required": ["evidence"],
            "additionalProperties": False,
        },
    },
    {
        "name": "freeze_transfers",
        "description": "MOCK PSP action: freeze outgoing transfers for this session after high-confidence triage.",
        "input_schema": {
            "type": "object",
            "properties": {"session_id": {"type": "string"}},
            "required": ["session_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "revoke_mandates",
        "description": "MOCK PSP action: revoke active AutoPay mandates after high-confidence triage.",
        "input_schema": {
            "type": "object",
            "properties": {"session_id": {"type": "string"}},
            "required": ["session_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "fetch_transaction",
        "description": "Fetch a real seeded/mock transaction by exact UTR, or set latest=true. Never invent a UTR.",
        "input_schema": {
            "type": "object",
            "properties": {
                "utr": {"type": "string", "description": "Exact UTR supplied by the user, if known"},
                "latest": {"type": "boolean", "description": "Set true to fetch the latest mock transaction"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "generate_dossier",
        "description": "Create a review-only MOCK UDIR/cybercrime JSON dossier and PDF after containment and transaction lookup.",
        "input_schema": {
            "type": "object",
            "properties": {"session_id": {"type": "string"}},
            "required": ["session_id"],
            "additionalProperties": False,
        },
    },
]


class ClassificationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    intent: Literal[
        "report_fraud",
        "stuck_payment",
        "accidental_transfer",
        "merchant_dispute",
        "preventive_check",
        "general_support",
    ]
    fraud_type: Literal[
        "fake_qr_collect",
        "screen_share_scam",
        "accidental_transfer",
        "merchant_double_debit",
        "unknown",
    ]
    severity: Literal["low", "medium", "high", "critical"]
    confidence: float = Field(ge=0, le=1)
    clarifying_question: str = Field(min_length=1)


CLASSIFIER_TOOL = {
    "name": "classification_result",
    "description": "Return the evidence-based fraud classification.",
    "input_schema": {
        "type": "object",
        "properties": {
            "intent": {
                "type": "string",
                "enum": [
                    "report_fraud",
                    "stuck_payment",
                    "accidental_transfer",
                    "merchant_dispute",
                    "preventive_check",
                    "general_support",
                ],
            },
            "fraud_type": {"type": "string", "enum": list(_FRAUD_TYPES)},
            "severity": {"type": "string", "enum": ["low", "medium", "high", "critical"]},
            "confidence": {"type": "number"},
            "clarifying_question": {"type": "string"},
        },
        "required": ["intent", "fraud_type", "severity", "confidence", "clarifying_question"],
        "additionalProperties": False,
    },
}


class AgentConfigurationError(RuntimeError):
    """Raised when the selected live LLM provider is not configured."""


class AgentProviderError(RuntimeError):
    """Raised when the configured LLM conversation call fails."""


@dataclass
class AgentSession:
    # Each turn is a complete user/assistant/tool exchange. This remains in RAM
    # only and is capped; neither transcript nor raw audio is persisted to SQLite.
    history: list[list[dict[str, Any]]] = field(default_factory=list)
    state: Literal["listening", "triaging", "containing", "filing", "done"] = "listening"
    classification: dict[str, Any] | None = None
    transaction: dict[str, Any] | None = None
    dossier_ready: bool = False
    frozen: bool = False
    mandates_revoked: bool = False
    language: str = "en"
    user_evidence: list[str] = field(default_factory=list)
    opened: bool = False
    last_activity_at: float = field(default_factory=time.time)
    lock: Lock = field(default_factory=Lock)


class AgentService:
    def __init__(
        self,
        database: Database,
        client: Any | None = None,
        model_name: str | None = None,
        files_dir: str | Path | None = None,
        provider_name: str | None = None,
    ):
        self.database = database
        self._client = client
        self.provider_name = (
            provider_name or os.getenv("LLM_PROVIDER", "gemini")
        ).strip().lower()
        if model_name:
            self.model_name = model_name
        elif self.provider_name == "groq":
            self.model_name = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
        else:
            self.model_name = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
        self.gemini_fallback_models = tuple(
            model.strip()
            for model in os.getenv(
                "GEMINI_FALLBACK_MODELS",
                "gemini-3.5-flash-lite,gemini-3.1-flash-lite,gemini-2.5-flash-lite",
            ).split(",")
            if model.strip()
        )
        self._sessions: dict[str, AgentSession] = {}
        self._sessions_lock = Lock()
        self.dossiers = DossierService(
            database,
            client_getter=self._get_client,
            model_name=self.model_name,
            files_dir=files_dir or Path(__file__).with_name("generated_files"),
        )

    def _get_session(self, session_id: str) -> AgentSession:
        with self._sessions_lock:
            return self._sessions.setdefault(session_id, AgentSession())

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client
        if self.provider_name == "gemini":
            api_key = os.getenv("GEMINI_API_KEY")
            if not api_key:
                raise AgentConfigurationError("GEMINI_API_KEY is not configured")
            from openai import OpenAI

            try:
                timeout = max(5.0, min(60.0, float(os.getenv("GEMINI_TIMEOUT_SECONDS", "20"))))
            except ValueError:
                timeout = 20.0
            self._client = GeminiLLMClient(
                OpenAI(
                    api_key=api_key,
                    base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
                    timeout=timeout,
                    max_retries=0,
                ),
                fallback_models=self.gemini_fallback_models,
            )
            return self._client
        if self.provider_name == "groq":
            api_key = os.getenv("GROQ_API_KEY")
            if not api_key:
                raise AgentConfigurationError("GROQ_API_KEY is not configured")
            from groq import Groq

            self._client = GroqLLMClient(
                Groq(api_key=api_key, timeout=45.0, max_retries=1)
            )
            return self._client
        raise AgentConfigurationError("LLM_PROVIDER must be 'gemini' or 'groq'")

    def _transition(
        self,
        session_id: str,
        context: AgentSession,
        new_state: Literal["listening", "triaging", "containing", "filing", "done"],
    ) -> None:
        if context.state == new_state:
            return
        old_state = context.state
        context.state = new_state
        self.database.record_event(
            session_id,
            "agent_state_transition",
            {"from": old_state, "to": new_state},
        )

    def _classify(self, evidence: str, lang: str) -> dict[str, Any]:
        """Run a second constrained LLM call for a typed classification."""
        response = self._get_client().messages.create(
            model=self.model_name,
            system=(
                CLASSIFIER_SYSTEM_PROMPT
                + f"\nThe selected user language is {_LANGUAGE_NAMES[lang]} ({lang})."
            ),
            max_tokens=220,
            messages=[{"role": "user", "content": evidence}],
            tools=[CLASSIFIER_TOOL],
            tool_choice={"type": "tool", "name": "classification_result"},
        )
        for block in response.content:
            if getattr(block, "type", None) == "tool_use" and block.name == "classification_result":
                return ClassificationResult.model_validate(block.input).model_dump()
        raise ValueError("Classifier did not return the required structured result")

    @staticmethod
    def _response_content(response: Any) -> list[dict[str, Any]]:
        normalized: list[dict[str, Any]] = []
        for block in response.content:
            block_type = getattr(block, "type", None)
            if block_type == "text":
                normalized.append({"type": "text", "text": block.text})
            elif block_type == "tool_use":
                tool_block = {
                    "type": "tool_use",
                    "id": block.id,
                    "name": block.name,
                    "input": block.input,
                }
                extra_content = getattr(block, "extra_content", None)
                if extra_content:
                    tool_block["extra_content"] = extra_content
                normalized.append(tool_block)
        return normalized

    @staticmethod
    def _tool_call_blocks(response: Any) -> list[Any]:
        return [
            block
            for block in response.content
            if getattr(block, "type", None) == "tool_use"
        ]

    @staticmethod
    def _spoken_reply(response: Any) -> str:
        text = " ".join(
            block.text.strip()
            for block in response.content
            if getattr(block, "type", None) == "text" and block.text.strip()
        ).strip()
        # Keep the spoken response within the product's two-sentence limit.
        sentences = re.split(r"(?<=[.!?।॥])\s+", text)
        return " ".join(sentences[:2]).strip()

    def _tool_result(
        self,
        name: str,
        arguments: dict[str, Any],
        session_id: str,
        context: AgentSession,
    ) -> tuple[str, dict[str, Any], str]:
        """Execute one allow-listed tool, enforcing session and confidence gates."""
        status = "completed"
        details: dict[str, Any]
        audit_action = f"agent_tool:{name}"

        try:
            if name == "classify_fraud":
                evidence = arguments.get("evidence")
                if not isinstance(evidence, str) or not evidence.strip():
                    raise ValueError("classification evidence is required")
                # The classifier receives actual session utterances, never
                # evidence invented or selectively rewritten by the agent LLM.
                classification = self._classify(
                    "\n".join(context.user_evidence[-MAX_HISTORY_TURNS:]),
                    context.language,
                )
                context.classification = classification
                details = classification

            elif name in {"freeze_transfers", "revoke_mandates", "generate_dossier"}:
                if arguments.get("session_id") != session_id:
                    status = "rejected_session_mismatch"
                    details = {"error": "tool session_id must match the active session"}
                elif name in {"freeze_transfers", "revoke_mandates"} and not self._can_contain(context):
                    status = "skipped_low_confidence"
                    details = {
                        "error": "confidence threshold not met; ask one clarifying question",
                        "confidence": (context.classification or {}).get("confidence"),
                    }
                elif name == "revoke_mandates" and not context.frozen:
                    status = "skipped_containment_order"
                    details = {"error": "freeze outgoing transfers before revoking mandates"}
                elif name == "freeze_transfers":
                    psp_mock.freeze_outgoing()  # MOCK PSP only; no real bank API.
                    self.database.freeze_outgoing()
                    context.frozen = True
                    audit_action = "freeze_outgoing"
                    details = {"provider": "MOCK_PSP", "frozen": True}
                    self._transition(session_id, context, "containing")
                elif name == "revoke_mandates":
                    psp_mock.revoke_mandates()  # MOCK PSP only; no real mandate API.
                    revoked = self.database.revoke_active_mandates()
                    context.mandates_revoked = True
                    audit_action = "revoke_mandates"
                    details = {"provider": "MOCK_PSP", "revoked_mandate_ids": revoked}
                    self._transition(session_id, context, "containing")
                else:
                    if not self._can_contain(context):
                        status = "skipped_low_confidence"
                        details = {"error": "confidence threshold not met"}
                    elif not context.frozen or not context.mandates_revoked:
                        status = "skipped_containment_order"
                        details = {"error": "contain transfers and revoke mandates before preparing a dossier"}
                    elif context.transaction is None:
                        status = "skipped_missing_transaction"
                        details = {"error": "fetch a transaction before preparing the dossier"}
                    else:
                        details = self.dossiers.create(session_id, context)
                        audit_action = "agent_dossier_tool"
                        self._transition(session_id, context, "filing")
                        self._transition(session_id, context, "done")
                        context.dossier_ready = True

            elif name == "fetch_transaction":
                utr = arguments.get("utr")
                latest = arguments.get("latest")
                if context.classification is not None and not self._can_contain(context):
                    status = "skipped_low_confidence"
                    details = {"error": "clarify the report before fetching incident details"}
                elif not context.frozen or not context.mandates_revoked:
                    status = "skipped_containment_order"
                    details = {"error": "contain transfers and revoke mandates before fetching incident details"}
                elif utr is not None and (not isinstance(utr, str) or not utr.strip()):
                    status = "invalid_arguments"
                    details = {"error": "utr must be a non-empty exact identifier"}
                elif utr and latest is True:
                    status = "invalid_arguments"
                    details = {"error": "provide either utr or latest=true, not both"}
                elif not utr and latest is False:
                    status = "invalid_arguments"
                    details = {"error": "provide an exact user-supplied utr or set latest=true"}
                elif latest is not None and not isinstance(latest, bool):
                    status = "invalid_arguments"
                    details = {"error": "latest must be a boolean"}
                elif utr and utr.casefold() not in "\n".join(context.user_evidence).casefold():
                    status = "rejected_unverified_utr"
                    details = {"error": "only an exact UTR provided by the user may be queried"}
                elif utr:
                    transaction = self.database.get_transaction(utr.upper())
                    context.transaction = transaction
                    details = {"found": transaction is not None, "transaction": transaction}
                else:
                    # latest=true is the safe default when the model has no exact UTR.
                    transaction = next(iter(self.database.get_transactions(1)), None)
                    context.transaction = transaction
                    details = {"found": transaction is not None, "transaction": transaction}
            else:
                status = "unknown_tool"
                details = {"error": "tool is not allow-listed"}
        except (ValidationError, ValueError) as error:
            status = "invalid_arguments"
            details = {"error": str(error)}
        except Exception:
            # Provider/adapter failures are deliberately opaque; do not persist prompts,
            # raw utterances, credentials, or upstream exception bodies in logs.
            status = "failed"
            details = {"error": "tool execution failed"}

        confidence = (context.classification or {}).get("confidence")
        audit_details: dict[str, Any] = {"tool": name, "status": status}
        if name == "classify_fraud" and context.classification:
            audit_details.update(
                {
                    key: context.classification[key]
                    for key in ("intent", "fraud_type", "severity", "confidence")
                }
            )
        elif name == "fetch_transaction":
            transaction = context.transaction
            audit_details["found"] = transaction is not None
            if transaction:
                audit_details.update(
                    {"utr": transaction["utr"], "amount": transaction["amount"], "category": transaction["category"]}
                )
        elif name in {"freeze_transfers", "revoke_mandates"}:
            audit_details["confidence"] = confidence
            if name == "revoke_mandates" and status == "completed":
                audit_details["revoked_mandate_ids"] = details.get("revoked_mandate_ids", [])
        elif name == "generate_dossier" and status == "completed":
            audit_details.update(
                {
                    "utr": details["cyber_report"]["transaction_utr"],
                    "fraud_type": details["cyber_report"]["incident_type"],
                }
            )

        timestamp = self.database.record_event(session_id, audit_action, audit_details)
        return status, details, timestamp

    @staticmethod
    def _can_contain(context: AgentSession) -> bool:
        classification = context.classification or {}
        return (
            classification.get("fraud_type") in _FRAUD_TYPES[:-1]
            and isinstance(classification.get("confidence"), (int, float))
            and classification["confidence"] >= CONFIDENCE_THRESHOLD
        )

    def create_dossier(self, session_id: str) -> dict[str, Any]:
        existing = self.database.get_dossier_for_session(session_id)
        if existing:
            return self.dossiers._response(existing)
        with self._sessions_lock:
            context = self._sessions.get(session_id)
        if context is None:
            raise DossierNotReady("No in-memory triage session exists for this dossier")
        with context.lock:
            artifact = self.dossiers.create(session_id, context)
            self._transition(session_id, context, "filing")
            self._transition(session_id, context, "done")
            context.dossier_ready = True
            context.last_activity_at = time.time()
            return artifact

    def select_dossier_transaction(self, session_id: str, utr: str) -> dict[str, Any]:
        with self._sessions_lock:
            context = self._sessions.get(session_id)
        if context is None:
            raise DossierNotReady("No in-memory triage session exists for this correction")
        with context.lock:
            if not context.frozen or not context.mandates_revoked or not self._can_contain(context):
                raise DossierNotReady("Complete high-confidence containment before correcting the draft")
            transaction = self.database.get_transaction(utr.upper())
            if transaction is None:
                raise TransactionNotFound("That UTR is not in the mock transaction history")
            dossier = self.dossiers.replace_transaction(session_id, context, transaction)
            context.transaction = transaction
            context.dossier_ready = True
            context.last_activity_at = time.time()
            return dossier

    def confirm_dossier(self, session_id: str, utr: str) -> dict[str, Any]:
        artifact = self.database.get_dossier_for_session(session_id)
        if artifact is None:
            raise DossierNotReady("Generate a dossier before confirming its details")
        current_utr = artifact["udir_payload"]["utr"]
        if utr.casefold() != current_utr.casefold():
            raise DossierDetailsMismatch("Confirm the UTR currently shown in the dossier")
        if not (
            self.database.has_session_action(session_id, "freeze_outgoing")
            and self.database.has_session_action(session_id, "revoke_mandates")
            and self.database.has_session_action(session_id, "dossier_generated")
        ):
            raise DossierNotReady("The draft is missing required containment or transaction steps")
        timestamp = self.database.record_event(
            session_id,
            "dossier_confirmed",
            {"utr": current_utr, "user_confirmed": True},
        )
        return {"confirmed": True, "ts": timestamp}

    def score_precheck(self, request: Any) -> dict[str, Any]:
        return score_precheck(
            self.database,
            request,
            client=self._get_client(),
            model_name=self.model_name,
        )

    def purge_expired_transcripts(self, older_than_minutes: int = 24 * 60) -> int:
        """Drop old in-memory transcripts while preserving SQLite redacted metadata."""
        cutoff = time.time() - max(1, older_than_minutes) * 60
        purged = 0
        with self._sessions_lock:
            stale = [
                (session_id, context)
                for session_id, context in self._sessions.items()
                if context.last_activity_at < cutoff
            ]
            for session_id, context in stale:
                if not context.lock.acquire(blocking=False):
                    continue
                try:
                    if context.last_activity_at < cutoff:
                        context.history.clear()
                        context.user_evidence.clear()
                        self._sessions.pop(session_id, None)
                        purged += 1
                finally:
                    context.lock.release()
        return purged

    def handle_message(self, request: Any) -> dict[str, Any]:
        session_id = request.session_id
        context = self._get_session(session_id)
        with context.lock:
            client = self._get_client()
            context.classification = None
            context.transaction = None
            context.dossier_ready = False
            context.frozen = False
            context.mandates_revoked = False
            context.language = request.lang
            context.last_activity_at = time.time()
            if not context.opened:
                self.database.record_event(
                    session_id, "agent_open", {"source": "POST /api/agent/message"}
                )
                context.opened = True
            context.user_evidence.append(request.text)
            context.user_evidence = context.user_evidence[-MAX_HISTORY_TURNS:]
            self._transition(session_id, context, "triaging")

            turn_messages: list[dict[str, Any]] = [{"role": "user", "content": request.text}]
            messages = [
                message
                for past_turn in context.history[-MAX_HISTORY_TURNS:]
                for message in past_turn
            ] + list(turn_messages)
            tool_calls: list[dict[str, Any]] = []
            final_reply = ""

            system = SYSTEM_PROMPT.format(
                language_name=_LANGUAGE_NAMES[request.lang],
                lang=request.lang,
                session_id=session_id,
                confidence_threshold=CONFIDENCE_THRESHOLD,
            )

            try:
                for _ in range(MAX_TOOL_ROUNDS):
                    response = client.messages.create(
                        model=self.model_name,
                        system=system,
                        max_tokens=700,
                        messages=messages,
                        tools=AGENT_TOOLS,
                    )
                    normalized = self._response_content(response)
                    calls = self._tool_call_blocks(response)
                    messages.append({"role": "assistant", "content": normalized})

                    if not calls:
                        final_reply = self._spoken_reply(response)
                        break

                    results: list[dict[str, Any]] = []
                    for call in calls:
                        name = call.name
                        arguments = call.input if isinstance(call.input, dict) else {}
                        if len(tool_calls) >= MAX_TOOL_CALLS:
                            status = "skipped_tool_limit"
                            result = {"error": "tool-call limit reached"}
                            timestamp = utc_now()
                        else:
                            status, result, timestamp = self._tool_result(
                                name, arguments, session_id, context
                            )
                        logged_arguments = arguments
                        if name == "classify_fraud":
                            logged_arguments = {"evidence": "[session evidence; not stored]"}
                        if name == "fetch_transaction" and "utr" in arguments and status != "completed":
                            marker = (
                                "[REJECTED_UNVERIFIED]"
                                if status == "rejected_unverified_utr"
                                else "[LOOKUP_NOT_EXECUTED]"
                            )
                            logged_arguments = {"utr": marker}
                        tool_calls.append(
                            {
                                "name": name,
                                "args": redact_sensitive_data(logged_arguments),
                                "status": status,
                                "ts": timestamp,
                            }
                        )
                        results.append(
                            {
                                "type": "tool_result",
                                "tool_use_id": call.id,
                                "content": json.dumps(result, ensure_ascii=False, default=str),
                                "is_error": status not in {"completed"},
                            }
                        )
                    messages.append({"role": "user", "content": results})

                if not final_reply:
                    raise AgentProviderError("agent did not produce a final spoken reply")
            except AgentProviderError:
                raise
            except Exception as error:
                raise AgentProviderError(
                    provider_error_summary(error, self.provider_name.title())
                ) from error

            if context.dossier_ready:
                self._transition(session_id, context, "done")
            classification = context.classification or {}
            if classification and (
                classification.get("confidence", 0) < CONFIDENCE_THRESHOLD
                or classification.get("fraud_type") == "unknown"
            ):
                question = classification.get("clarifying_question", "").strip()
                if question:
                    # The constrained classifier generated this localized single
                    # question; use it to enforce the low-confidence safety rule.
                    final_reply = re.split(r"(?<=[.!?।॥])\s+", question, maxsplit=1)[0]
                    if not final_reply.endswith(("?", "？")):
                        final_reply += "?"

            # Keep exactly this completed interaction, not a flattened copy of prior
            # turns. Store the actual final line returned by this endpoint.
            prior_count = sum(len(turn) for turn in context.history[-MAX_HISTORY_TURNS:])
            current_messages = messages[prior_count:]
            if current_messages and current_messages[-1]["role"] == "assistant":
                current_messages[-1] = {
                    "role": "assistant",
                    "content": [{"type": "text", "text": final_reply}],
                }
            context.history.append(current_messages)
            context.history = context.history[-MAX_HISTORY_TURNS:]
            context.last_activity_at = time.time()

            return {
                "reply_text": final_reply,
                "lang": request.lang,
                "intent": classification.get("intent", "general_support"),
                "fraud_type": classification.get("fraud_type"),
                "severity": classification.get("severity", "unknown"),
                "tool_calls": tool_calls,
                "state": context.state,
            }
