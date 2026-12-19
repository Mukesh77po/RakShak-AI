import json
from types import SimpleNamespace

from llm_client import GeminiLLMClient, GroqLLMClient, provider_error_summary


class FakeGroqClient:
    def __init__(self, response):
        self.response = response
        self.last_request = None
        self.chat = SimpleNamespace(
            completions=SimpleNamespace(create=self.create_completion)
        )

    def create_completion(self, **kwargs):
        self.last_request = kwargs
        return self.response


def fake_response(*, text=None, tool_call=None, tool_extra_content=None):
    calls = []
    if tool_call:
        name, arguments, call_id = tool_call
        calls.append(
            SimpleNamespace(
                id=call_id,
                function=SimpleNamespace(name=name, arguments=json.dumps(arguments)),
                extra_content=tool_extra_content,
            )
        )
    message = SimpleNamespace(content=text, tool_calls=calls)
    return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def test_groq_adapter_translates_forced_tool_and_parses_arguments():
    raw = FakeGroqClient(
        fake_response(
            text=json.dumps({
                    "intent": "report_fraud",
                    "fraud_type": "fake_qr_collect",
                    "severity": "high",
                    "confidence": 0.97,
                    "clarifying_question": "Which payment?",
                })
        )
    )
    client = GroqLLMClient(raw)
    response = client.messages.create(
        model="test-model",
        system="fixed system prompt",
        max_tokens=200,
        messages=[{"role": "user", "content": "I lost money"}],
        tools=[
            {
                "name": "classification_result",
                "description": "Classify the report",
                "input_schema": {"type": "object", "properties": {"fraud_type": {"type": "string"}}},
            }
        ],
        tool_choice={"type": "tool", "name": "classification_result"},
    )

    assert raw.last_request["response_format"]["type"] == "json_schema"
    assert raw.last_request["response_format"]["json_schema"]["name"] == "classification_result"
    assert raw.last_request["response_format"]["json_schema"]["strict"] is False
    assert raw.last_request["max_completion_tokens"] == 200
    assert "tools" not in raw.last_request
    assert "tool_choice" not in raw.last_request
    assert raw.last_request["messages"][-1] == {"role": "user", "content": "I lost money"}
    assert "parallel_tool_calls" not in raw.last_request
    assert response.content[0].type == "tool_use"
    assert response.content[0].input["confidence"] == 0.97


def test_groq_adapter_rebuilds_assistant_tool_history_and_results():
    raw = FakeGroqClient(fake_response(text="done"))
    client = GroqLLMClient(raw)
    client.messages.create(
        model="test-model",
        system="system",
        max_tokens=200,
        messages=[
            {"role": "user", "content": "freeze my account"},
            {
                "role": "assistant",
                "content": [
                    {
                        "type": "tool_use",
                        "id": "freeze-1",
                        "name": "freeze_transfers",
                        "input": {"session_id": "session-1"},
                    }
                ],
            },
            {
                "role": "user",
                "content": [
                    {
                        "type": "tool_result",
                        "tool_use_id": "freeze-1",
                        "content": '{"frozen":true}',
                        "is_error": False,
                    }
                ],
            },
        ],
        tools=[
            {
                "name": "freeze_transfers",
                "description": "Freeze mock transfers.",
                "input_schema": {"type": "object", "properties": {}},
            }
        ],
    )

    messages = raw.last_request["messages"]
    assert raw.last_request["parallel_tool_calls"] is False
    assert messages[0] == {"role": "system", "content": "system"}
    assert messages[2]["tool_calls"][0]["id"] == "freeze-1"
    assert messages[2]["tool_calls"][0]["function"]["name"] == "freeze_transfers"
    assert messages[3] == {
        "role": "tool",
        "tool_call_id": "freeze-1",
        "content": '{"frozen":true}',
    }


def test_groq_error_diagnostic_shows_status_without_exposing_secret():
    error = RuntimeError("request failed")
    error.status_code = 403
    error.body = {"error": {"code": "model_access_denied", "message": "secret gsk_do_not_show"}}
    summary = provider_error_summary(error)
    assert summary == (
        "AI request failed (HTTP 403, code=model_access_denied, "
        "message=secret redacted)"
    )
    assert "gsk_" not in summary


def test_gemini_adapter_uses_json_schema_and_google_compatible_token_field():
    raw = FakeGroqClient(
        fake_response(
            text=json.dumps(
                {
                    "risk": "low",
                    "reasons": [],
                    "urgency_language": False,
                    "warn_text": "Check the recipient before paying.",
                }
            )
        )
    )
    response = GeminiLLMClient(raw).messages.create(
        model="gemini-3.8-flash",
        system="Return the schema in JSON.",
        max_tokens=160,
        messages=[{"role": "user", "content": "Assess this demo payment."}],
        tools=[
            {
                "name": "precheck_result",
                "description": "Return the structured risk result.",
                "input_schema": {
                    "type": "object",
                    "properties": {"risk": {"type": "string"}},
                    "required": ["risk"],
                    "additionalProperties": False,
                },
            }
        ],
        tool_choice={"type": "tool", "name": "precheck_result"},
    )

    assert raw.last_request["model"] == "gemini-3.8-flash"
    assert raw.last_request["max_tokens"] == 160
    assert "max_completion_tokens" not in raw.last_request
    assert raw.last_request["response_format"]["type"] == "json_schema"
    assert "additionalProperties" not in raw.last_request["response_format"]["json_schema"]["schema"]
    assert response.content[0].name == "precheck_result"
    assert response.content[0].input["risk"] == "low"


def test_gemini_function_tools_omit_openapi_only_schema_keywords():
    raw = FakeGroqClient(
        fake_response(
            tool_call=("freeze_transfers", {"session_id": "demo-1"}, "call-1")
        )
    )
    GeminiLLMClient(raw).messages.create(
        model="gemini-3.5-flash-lite",
        system="system",
        max_tokens=100,
        messages=[{"role": "user", "content": "Stop outgoing payments."}],
        tools=[
            {
                "name": "freeze_transfers",
                "description": "Mock-only action.",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "session_id": {"type": "string"},
                        "details": {
                            "type": "object",
                            "properties": {"reason": {"type": "string"}},
                            "additionalProperties": False,
                        },
                    },
                    "required": ["session_id"],
                    "additionalProperties": False,
                    "$schema": "https://json-schema.org/draft/2020-12/schema",
                },
            }
        ],
    )

    parameters = raw.last_request["tools"][0]["function"]["parameters"]
    assert "$schema" not in parameters
    assert "additionalProperties" not in parameters
    assert "additionalProperties" not in parameters["properties"]["details"]


def test_gemini_tool_history_preserves_thought_signature_and_omits_null_content():
    signature = {"google": {"thought_signature": "signature-data"}}
    raw = FakeGroqClient(
        fake_response(
            text=None,
            tool_call=("classify_fraud", {"evidence": "reported QR loss"}, "call-gemini"),
            tool_extra_content=signature,
        )
    )
    client = GeminiLLMClient(raw)
    response = client.messages.create(
        model="gemini-3.5-flash-lite",
        system="system",
        max_tokens=100,
        messages=[{"role": "user", "content": "I lost money to a QR scam"}],
        tools=[
            {
                "name": "classify_fraud",
                "description": "Classify user evidence.",
                "input_schema": {
                    "type": "object",
                    "properties": {"evidence": {"type": "string"}},
                },
            }
        ],
    )
    tool_block = response.content[0]
    assert tool_block.extra_content == signature

    client.messages.create(
        model="gemini-3.5-flash-lite",
        system="system",
        max_tokens=100,
        messages=[
            {"role": "user", "content": "I lost money to a QR scam"},
            {
                "role": "assistant",
                "content": [
                    {
                        "type": "tool_use",
                        "id": tool_block.id,
                        "name": tool_block.name,
                        "input": tool_block.input,
                        "extra_content": tool_block.extra_content,
                    }
                ],
            },
            {
                "role": "user",
                "content": [
                    {
                        "type": "tool_result",
                        "tool_use_id": tool_block.id,
                        "content": '{"fraud_type":"fake_qr_collect"}',
                        "is_error": False,
                    }
                ],
            },
        ],
        tools=[
            {
                "name": "classify_fraud",
                "description": "Classify user evidence.",
                "input_schema": {
                    "type": "object",
                    "properties": {"evidence": {"type": "string"}},
                },
            }
        ],
    )

    assistant_tool_message = raw.last_request["messages"][2]
    assert "content" not in assistant_tool_message
    assert assistant_tool_message["tool_calls"][0]["extra_content"] == signature


def test_gemini_model_error_falls_back_to_next_configured_flash_model():
    class FallbackGeminiClient(FakeGroqClient):
        def __init__(self):
            super().__init__(fake_response(text="ready on fallback"))
            self.models = []

        def create_completion(self, **kwargs):
            self.models.append(kwargs["model"])
            if len(self.models) == 1:
                error = RuntimeError("model-specific function schema error")
                error.status_code = 400
                error.body = {
                    "error": {
                        "code": "invalid_argument",
                        "message": "The selected model rejected the function schema.",
                    }
                }
                raise error
            self.last_request = kwargs
            return self.response

    raw = FallbackGeminiClient()
    result = GeminiLLMClient(
        raw,
        fallback_models=("gemini-3.1-flash-lite", "gemini-2.5-flash-lite"),
    ).messages.create(
        model="gemini-3.8-flash",
        system="system",
        max_tokens=100,
        messages=[{"role": "user", "content": "hello"}],
    )

    assert raw.models == ["gemini-3.8-flash", "gemini-3.1-flash-lite"]
    assert raw.last_request["reasoning_effort"] == "low"
    assert result.content[0].text == "ready on fallback"


def test_groq_tool_generation_failure_retries_once_at_lower_temperature():
    class RetryGroqClient(FakeGroqClient):
        def __init__(self):
            super().__init__(fake_response(text="ready"))
            self.temperatures = []

        def create_completion(self, **kwargs):
            self.temperatures.append(kwargs["temperature"])
            if len(self.temperatures) == 1:
                error = RuntimeError("tool call generation failed")
                error.status_code = 400
                error.body = {
                    "error": {
                        "code": "tool_use_failed",
                        "failed_generation": {"reason": "Tool call arguments are not valid JSON"},
                    }
                }
                raise error
            return self.response

    raw = RetryGroqClient()
    result = GroqLLMClient(raw).messages.create(
        model="test-model",
        system="system",
        max_tokens=20,
        messages=[{"role": "user", "content": "hello"}],
    )

    assert raw.temperatures == [0.2, 0.0]
    assert result.content[0].text == "ready"


def test_groq_tool_error_summary_includes_safe_failure_reason():
    error = RuntimeError("tool call generation failed")
    error.status_code = 400
    error.body = {
        "error": {
            "code": "tool_use_failed",
            "failed_generation": {"reason": "Tool call arguments are not valid JSON"},
        }
    }
    assert provider_error_summary(error, "Groq") == (
        "Groq request failed (HTTP 400, code=tool_use_failed, "
        "reason=Tool call arguments are not valid JSON)"
    )


def test_gemini_adapter_uses_openai_compatible_chat_shape_and_google_model_tokens():
    raw = FakeGroqClient(fake_response(text="ready"))
    client = GeminiLLMClient(raw)
    response = client.messages.create(
        model="gemini-3.8-flash",
        system="system",
        max_tokens=128,
        messages=[{"role": "user", "content": "hello"}],
    )

    assert raw.last_request["model"] == "gemini-3.8-flash"
    assert raw.last_request["max_tokens"] == 128
    assert "max_completion_tokens" not in raw.last_request
    assert raw.last_request["messages"][0] == {"role": "system", "content": "system"}
    assert response.content[0].text == "ready"
