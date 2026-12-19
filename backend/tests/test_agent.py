import io
import json
import sys
import time
from types import SimpleNamespace

from fastapi.testclient import TestClient
from pypdf import PdfReader
import pytest

from agent import AgentService
from main import create_app


def text_block(text):
    return SimpleNamespace(type="text", text=text)


def tool_block(name, arguments, tool_id):
    return SimpleNamespace(type="tool_use", name=name, input=arguments, id=tool_id)


def response(*blocks):
    return SimpleNamespace(content=list(blocks))


class ScriptedMessages:
    """Fake Groq-compatible Messages client: scripted responses, no network/key."""

    def __init__(self, agent_responses, classification, precheck=None):
        self.agent_responses = list(agent_responses)
        self.classification = classification
        self.precheck = precheck
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        tool_choice = kwargs.get("tool_choice") or {}
        if tool_choice.get("name") == "classification_result":
            return response(tool_block("classification_result", self.classification, "classify-1"))
        if tool_choice.get("name") == "precheck_result":
            return response(tool_block("precheck_result", self.precheck, "risk-1"))
        if "Write a concise incident narrative" in kwargs.get("system", ""):
            return response(
                text_block(
                    "The user reports a disputed UPI payment. The mock transaction record "
                    "shows the fetched transaction details for review."
                )
            )
        return self.agent_responses.pop(0)


class FakeLLM:
    def __init__(self, agent_responses, classification, precheck=None):
        self.messages = ScriptedMessages(agent_responses, classification, precheck)


def incident_client(tmp_path, classification, freeze_session="demo-session"):
    fake = FakeLLM(
        [
            response(tool_block("classify_fraud", {"evidence": "QR payment lost 9876543210"}, "call-classify")),
            response(
                tool_block("freeze_transfers", {"session_id": freeze_session}, "call-freeze"),
                tool_block("revoke_mandates", {"session_id": "demo-session"}, "call-revoke"),
                tool_block("fetch_transaction", {"latest": True}, "call-fetch"),
                tool_block("generate_dossier", {"session_id": "demo-session"}, "call-dossier"),
            ),
            response(text_block("मैंने खाते को सुरक्षित किया है। रिपोर्ट का मसौदा समीक्षा के लिए तैयार है।")),
        ],
        classification,
    )
    app = create_app(tmp_path / "agent.sqlite3", llm_client=fake, model_name="test-model")
    return TestClient(app), fake


def test_agent_tool_loop_containment_order_and_mock_dossier(tmp_path):
    client, fake = incident_client(
        tmp_path,
        {
            "intent": "report_fraud",
            "fraud_type": "fake_qr_collect",
            "severity": "high",
            "confidence": 0.96,
            "clarifying_question": "Which QR payment did you mean?",
        },
    )
    with client:
        response = client.post(
            "/api/agent/message",
            json={"session_id": "demo-session", "text": "QR scan kiya aur paise kat gaye", "lang": "hi"},
        )
        dossier_response = client.post("/api/dossier/demo-session")
        assert dossier_response.status_code == 200
        assert dossier_response.json()["pdf_url"].startswith("http://testserver/files/")
        confirmation = client.post(
            "/api/dossier/demo-session/confirm",
            json={"utr": dossier_response.json()["udir_payload"]["utr"]},
        )
        assert confirmation.status_code == 200
        pdf_response = client.get(dossier_response.json()["pdf_url"])
        mark_legit = client.post("/api/sessions/demo-session/mark-legit")
        assert mark_legit.status_code == 200
        assert client.get("/api/metrics").json()["false_positive_rate"] == 1

    assert response.status_code == 200
    assert pdf_response.status_code == 200
    pdf_reader = PdfReader(io.BytesIO(pdf_response.content))
    assert len(pdf_reader.pages) >= 1
    assert "Prototype - simulated filing" in pdf_reader.pages[0].extract_text()
    assert json.loads(json.dumps(dossier_response.json()["udir_payload"]))["mock"] is True
    assert dossier_response.json()["udir_payload"]["fraud_type"] == "fake_qr_collect"
    result = response.json()
    assert result["fraud_type"] == "fake_qr_collect"
    assert result["state"] == "done"
    assert [call["name"] for call in result["tool_calls"]] == [
        "classify_fraud",
        "freeze_transfers",
        "revoke_mandates",
        "fetch_transaction",
        "generate_dossier",
    ]
    assert all(call["status"] == "completed" for call in result["tool_calls"])
    assert "9876543210" not in str(result["tool_calls"])
    assert fake.messages.calls[0]["model"] == "test-model"
    assert "Hindi" in fake.messages.calls[0]["system"]
    classifier_call = next(call for call in fake.messages.calls if call.get("tool_choice"))
    assert classifier_call["messages"][0]["content"] == "QR scan kiya aur paise kat gaye"
    database = client.app.state.database
    with database.session() as connection:
        audit_rows = connection.execute(
            "SELECT action, details_json FROM session_events ORDER BY event_id"
        ).fetchall()
    assert [row["action"] for row in audit_rows if row["action"] == "agent_state_transition"] == [
        "agent_state_transition",
        "agent_state_transition",
        "agent_state_transition",
        "agent_state_transition",
    ]
    assert all("QR scan kiya aur paise kat gaye" not in row["details_json"] for row in audit_rows)
    assert database.metrics()["median_ttcf_sec"] < 90


@pytest.mark.parametrize(
    ("fraud_type", "lang"),
    [
        ("fake_qr_collect", "hi"),
        ("screen_share_scam", "kn"),
        ("accidental_transfer", "ta"),
        ("merchant_double_debit", "en"),
    ],
)
def test_e2e_scenarios_ttc_under_90_and_pdf_json_valid(tmp_path, fraud_type, lang):
    client, _ = incident_client(
        tmp_path,
        {
            "intent": "report_fraud",
            "fraud_type": fraud_type,
            "severity": "high",
            "confidence": 0.97,
            "clarifying_question": "Which transaction should I check?",
        },
    )
    with client:
        response = client.post(
            "/api/agent/message",
            json={"session_id": "demo-session", "text": "Please help with this disputed UPI payment", "lang": lang},
        )
        assert response.status_code == 200
        assert response.json()["state"] == "done"
        dossier = client.post("/api/dossier/demo-session")
        assert dossier.status_code == 200
        data = dossier.json()
        pdf = client.get(data["pdf_url"])
        confirmation = client.post(
            "/api/dossier/demo-session/confirm",
            json={"utr": data["udir_payload"]["utr"]},
        )
        metrics = client.get("/api/metrics").json()

    assert confirmation.status_code == 200
    udir = json.loads(json.dumps(data["udir_payload"]))
    cyber_report = json.loads(json.dumps(data["cyber_report"]))
    expected_reason_codes = {
        "fake_qr_collect": "MOCK_UPI_QR_COLLECT_FRAUD",
        "screen_share_scam": "MOCK_REMOTE_ACCESS_UPI_FRAUD",
        "accidental_transfer": "MOCK_WRONG_BENEFICIARY_TRANSFER",
        "merchant_double_debit": "MOCK_DUPLICATE_MERCHANT_DEBIT",
    }
    assert udir["reason_code"] == expected_reason_codes[fraud_type]
    assert cyber_report["incident_type"] == fraud_type
    assert cyber_report["narrative"]
    assert metrics["sessions"] == 1
    assert metrics["median_ttcf_sec"] < 90
    reader = PdfReader(io.BytesIO(pdf.content))
    assert len(reader.pages) >= 1
    assert "Prototype - simulated filing" in reader.pages[0].extract_text()


def test_wrong_transaction_can_be_replaced_and_requires_reconfirmation(tmp_path):
    client, _ = incident_client(
        tmp_path,
        {
            "intent": "report_fraud",
            "fraud_type": "screen_share_scam",
            "severity": "high",
            "confidence": 0.97,
            "clarifying_question": "Which transaction should I check?",
        },
    )
    with client:
        agent_result = client.post(
            "/api/agent/message",
            json={"session_id": "demo-session", "text": "Money left after screen sharing", "lang": "en"},
        )
        assert agent_result.status_code == 200
        initial_dossier = client.post("/api/dossier/demo-session").json()
        correction = client.post(
            "/api/dossier/demo-session/select-transaction",
            json={"utr": "UTR2026000002"},
        )
        assert correction.status_code == 200
        corrected = correction.json()
        old_confirmation = client.post(
            "/api/dossier/demo-session/confirm",
            json={"utr": initial_dossier["udir_payload"]["utr"]},
        )
        new_confirmation = client.post(
            "/api/dossier/demo-session/confirm",
            json={"utr": corrected["udir_payload"]["utr"]},
        )

    assert corrected["udir_payload"]["utr"] == "UTR2026000002"
    assert corrected["cyber_report"]["transaction_utr"] == "UTR2026000002"
    assert old_confirmation.status_code == 409
    assert new_confirmation.status_code == 200
    assert client.app.state.database.has_session_action("demo-session", "transaction_selected")
    assert client.app.state.database.metrics()["median_ttcf_sec"] < 90


def test_precheck_combines_rules_llm_and_localized_warning(tmp_path):
    fake = FakeLLM(
        [],
        classification={},
        precheck={
            "risk": "medium",
            "reasons": ["urgency_language"],
            "urgency_language": True,
            "warn_text": (
                "कॉल पर जल्दी में भुगतान न करें—पहले प्राप्तकर्ता की पुष्टि करें। "
                "फिर अलग से पुष्टि करें।"
            ),
        },
    )
    app = create_app(tmp_path / "risk.sqlite3", llm_client=fake)
    with TestClient(app) as client:
        response = client.post(
            "/api/precheck",
            json={
                "payee_vpa": "new-person@okbank",
                "amount": 20000,
                "on_call": True,
                "urgency_text": "Bhaiya jaldi bhejo, call mat kaato",
                "lang": "hi",
            },
        )
        blacklisted = client.post(
            "/api/precheck",
            json={"payee_vpa": "collect-fast@okscam", "amount": 100, "on_call": False},
        )
        first_time_on_call = client.post(
            "/api/precheck",
            json={
                "payee_vpa": "call-new@okbank",
                "amount": 100,
                "on_call": True,
                "lang": "en",
            },
        )

    assert response.status_code == 200
    result = response.json()
    assert result["risk"] == "high"  # rule-based floor cannot be lowered by the LLM
    assert result["lang"] == "hi"
    assert "urgency_language" in result["reasons"]
    assert "first_time_payee" in result["reasons"]
    assert "फिर अलग से पुष्टि करें" not in result["warn_text"]
    assert "jaldi" not in result["warn_text"]
    assert blacklisted.status_code == 200
    assert blacklisted.json()["risk"] == "high"
    assert "mock_blacklist_match" in blacklisted.json()["reasons"]
    assert blacklisted.json()["lang"] == "hi"  # omitted lang falls back to the seeded profile.
    assert first_time_on_call.status_code == 200
    assert first_time_on_call.json()["risk"] == "high"
    assert "first_time_payee" in first_time_on_call.json()["reasons"]
    assert "active_call" in first_time_on_call.json()["reasons"]


def test_transcript_purge_keeps_redacted_session_metrics(tmp_path):
    fake = FakeLLM([response(text_block("I can help."))], classification={})
    app = create_app(tmp_path / "purge.sqlite3", llm_client=fake)
    with TestClient(app) as client:
        result = client.post(
            "/api/agent/message",
            json={"session_id": "purge-test", "text": "Need help", "lang": "en"},
        )
        assert result.status_code == 200
        service = client.app.state.agent_service
        service._sessions["purge-test"].last_activity_at = time.time() - 7200
        assert service.purge_expired_transcripts(older_than_minutes=60) == 1
        assert "purge-test" not in service._sessions
        assert client.get("/api/metrics").json()["sessions"] == 1


def test_low_confidence_never_freezes_or_revokes(tmp_path):
    client, _ = incident_client(
        tmp_path,
        {
            "intent": "report_fraud",
            "fraud_type": "unknown",
            "severity": "low",
            "confidence": 0.42,
            "clarifying_question": "Did you send money or only scan the QR?",
        },
    )
    with client:
        response = client.post(
            "/api/agent/message",
            json={"session_id": "demo-session", "text": "Something odd happened", "lang": "en"},
        )

    assert response.status_code == 200
    result = response.json()
    calls = {call["name"]: call for call in result["tool_calls"]}
    assert calls["freeze_transfers"]["status"] == "skipped_low_confidence"
    assert calls["revoke_mandates"]["status"] == "skipped_low_confidence"
    assert result["state"] == "triaging"
    assert result["reply_text"].count("?") == 1

    database = client.app.state.database
    assert database.is_outgoing_frozen() is False
    assert [item["status"] for item in database.get_user()["mandates"]] == ["active", "active"]


def test_agent_rejects_tool_for_another_session(tmp_path):
    client, _ = incident_client(
        tmp_path,
        {
            "intent": "report_fraud",
            "fraud_type": "accidental_transfer",
            "severity": "high",
            "confidence": 0.91,
            "clarifying_question": "Which payment did you send by mistake?",
        },
        freeze_session="some-other-session",
    )
    with client:
        response = client.post(
            "/api/agent/message",
            json={"session_id": "demo-session", "text": "Sent money to the wrong person", "lang": "en"},
        )

    assert response.status_code == 200
    freeze_call = next(call for call in response.json()["tool_calls"] if call["name"] == "freeze_transfers")
    assert freeze_call["status"] == "rejected_session_mismatch"
    assert client.app.state.database.is_outgoing_frozen() is False


def test_agent_rejects_utr_not_given_by_user(tmp_path):
    fake = FakeLLM(
        [
            response(tool_block("classify_fraud", {"evidence": "reported payment"}, "call-classify")),
            response(
                tool_block("freeze_transfers", {"session_id": "utr-test"}, "call-freeze"),
                tool_block("revoke_mandates", {"session_id": "utr-test"}, "call-revoke"),
                tool_block(
                    "fetch_transaction",
                    {"utr": "UTR2026000001"},
                    "call-fetch",
                )
            ),
            response(text_block("I could not verify that transaction identifier.")),
        ],
        {
            "intent": "report_fraud",
            "fraud_type": "fake_qr_collect",
            "severity": "high",
            "confidence": 0.94,
            "clarifying_question": "Which payment should I check?",
        },
    )
    app = create_app(tmp_path / "utr.sqlite3", llm_client=fake)
    with TestClient(app) as client:
        result = client.post(
            "/api/agent/message",
            json={"session_id": "utr-test", "text": "I lost money", "lang": "en"},
        )

    assert result.status_code == 200
    fetch_call = next(call for call in result.json()["tool_calls"] if call["name"] == "fetch_transaction")
    assert fetch_call["status"] == "rejected_unverified_utr"
    assert fetch_call["args"]["utr"] == "[REJECTED_UNVERIFIED]"
    assert client.app.state.agent_service._get_session("utr-test").transaction is None


def test_agent_requires_selected_provider_key_when_not_injected(tmp_path, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    app = create_app(tmp_path / "no-key.sqlite3")
    with TestClient(app) as client:
        response = client.post(
            "/api/agent/message",
            json={"session_id": "missing-key", "text": "hello", "lang": "en"},
        )
    assert response.status_code == 503
    assert "GEMINI_API_KEY" in response.json()["detail"]


def test_agent_keeps_provider_metadata_attached_to_tool_calls():
    block = tool_block("classify_fraud", {"evidence": "QR debit"}, "gemini-call")
    block.extra_content = {"google": {"thought_signature": "sig"}}

    normalized = AgentService._response_content(response(block))

    assert normalized[0]["extra_content"] == {
        "google": {"thought_signature": "sig"}
    }


def test_agent_builds_gemini_client_from_server_key_and_uses_google_endpoint(tmp_path, monkeypatch):
    from main import create_app

    captured = {}

    class FakeOpenAIClient:
        def __init__(self, **kwargs):
            captured.update(kwargs)
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=lambda **_: None))

    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "server-only-test-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-test-model")
    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=FakeOpenAIClient))

    app = create_app(tmp_path / "gemini-provider.sqlite3")
    service = app.state.agent_service
    client = service._get_client()

    assert client.__class__.__name__ == "GeminiLLMClient"
    assert service.model_name == "gemini-test-model"
    assert captured["base_url"] == "https://generativelanguage.googleapis.com/v1beta/openai/"
    assert captured["api_key"] == "server-only-test-key"


def test_conversation_history_is_scoped_per_session(tmp_path):
    fake = FakeLLM(
        [
            response(text_block("I hear you.")),
            response(text_block("I can help.")),
            response(text_block("I remember this session.")),
        ],
        {
            "intent": "general_support",
            "fraud_type": "unknown",
            "severity": "low",
            "confidence": 0.3,
            "clarifying_question": "",
        },
    )
    app = create_app(tmp_path / "history.sqlite3", llm_client=fake)
    with TestClient(app) as client:
        for session_id, text in [
            ("session-a", "private first-session phrase"),
            ("session-b", "second-session phrase"),
            ("session-a", "follow-up"),
        ]:
            result = client.post(
                "/api/agent/message",
                json={"session_id": session_id, "text": text, "lang": "en"},
            )
            assert result.status_code == 200

    first_b_messages = str(fake.messages.calls[1]["messages"])
    second_a_messages = str(fake.messages.calls[2]["messages"])
    assert "private first-session phrase" not in first_b_messages
    assert "private first-session phrase" in second_a_messages
    assert "second-session phrase" not in second_a_messages
