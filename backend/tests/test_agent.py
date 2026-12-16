from types import SimpleNamespace

from fastapi.testclient import TestClient

from main import create_app


def text_block(text):
    return SimpleNamespace(type="text", text=text)


def tool_block(name, arguments, tool_id):
    return SimpleNamespace(type="tool_use", name=name, input=arguments, id=tool_id)


def response(*blocks):
    return SimpleNamespace(content=list(blocks))


class ScriptedMessages:
    """Fake Anthropic Messages client: scripted responses, no network/API key."""

    def __init__(self, agent_responses, classification):
        self.agent_responses = list(agent_responses)
        self.classification = classification
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if kwargs.get("tool_choice"):
            return response(tool_block("classification_result", self.classification, "classify-1"))
        return self.agent_responses.pop(0)


class FakeAnthropic:
    def __init__(self, agent_responses, classification):
        self.messages = ScriptedMessages(agent_responses, classification)


def incident_client(tmp_path, classification, freeze_session="demo-session"):
    fake = FakeAnthropic(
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
    app = create_app(tmp_path / "agent.sqlite3", anthropic_client=fake, model_name="test-model")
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

    assert response.status_code == 200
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
    fake = FakeAnthropic(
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
    app = create_app(tmp_path / "utr.sqlite3", anthropic_client=fake)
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


def test_agent_requires_anthropic_key_when_not_injected(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    app = create_app(tmp_path / "no-key.sqlite3")
    with TestClient(app) as client:
        response = client.post(
            "/api/agent/message",
            json={"session_id": "missing-key", "text": "hello", "lang": "en"},
        )
    assert response.status_code == 503


def test_conversation_history_is_scoped_per_session(tmp_path):
    fake = FakeAnthropic(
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
    app = create_app(tmp_path / "history.sqlite3", anthropic_client=fake)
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
