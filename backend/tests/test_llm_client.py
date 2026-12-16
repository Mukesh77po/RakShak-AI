import json
from types import SimpleNamespace

from llm_client import GroqLLMClient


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


def fake_response(*, text=None, tool_call=None):
    calls = []
    if tool_call:
        name, arguments, call_id = tool_call
        calls.append(
            SimpleNamespace(
                id=call_id,
                function=SimpleNamespace(name=name, arguments=json.dumps(arguments)),
            )
        )
    message = SimpleNamespace(content=text, tool_calls=calls)
    return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def test_groq_adapter_translates_forced_tool_and_parses_arguments():
    raw = FakeGroqClient(
        fake_response(
            tool_call=(
                "classification_result",
                {
                    "intent": "report_fraud",
                    "fraud_type": "fake_qr_collect",
                    "severity": "high",
                    "confidence": 0.97,
                    "clarifying_question": "Which payment?",
                },
                "call-1",
            )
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

    assert raw.last_request["tool_choice"] == {
        "type": "function",
        "function": {"name": "classification_result"},
    }
    assert raw.last_request["max_completion_tokens"] == 200
    assert raw.last_request["tools"][0]["function"]["parameters"]["type"] == "object"
    assert raw.last_request["messages"][-1] == {"role": "user", "content": "I lost money"}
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
    )

    messages = raw.last_request["messages"]
    assert messages[0] == {"role": "system", "content": "system"}
    assert messages[2]["tool_calls"][0]["id"] == "freeze-1"
    assert messages[2]["tool_calls"][0]["function"]["name"] == "freeze_transfers"
    assert messages[3] == {
        "role": "tool",
        "tool_call_id": "freeze-1",
        "content": '{"frozen":true}',
    }
