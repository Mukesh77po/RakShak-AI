"""Groq/OpenAI-compatible chat-completions adapter for the agent's tool-loop format."""

import json
import re
from types import SimpleNamespace
from typing import Any


def provider_error_summary(error: Exception) -> str:
    """Expose only safe Groq status/code diagnostics, never headers or credentials."""
    status = getattr(error, "status_code", None)
    code = getattr(error, "code", None)
    body = getattr(error, "body", None)
    if not code and isinstance(body, dict):
        details = body.get("error", body)
        if isinstance(details, dict):
            code = details.get("code")
    safe_code = re.sub(r"[^A-Za-z0-9_.-]", "", str(code)) if code else ""
    if status:
        suffix = f", code={safe_code}" if safe_code else ""
        return f"Groq request failed (HTTP {status}{suffix})"
    return f"Groq request failed ({type(error).__name__})"


class _Messages:
    def __init__(self, client: Any):
        self.client = client

    @staticmethod
    def _tools(tools: list[dict[str, Any]] | None) -> list[dict[str, Any]] | None:
        if not tools:
            return None
        return [
            {
                "type": "function",
                "function": {
                    "name": tool["name"],
                    "description": tool.get("description", ""),
                    "parameters": tool["input_schema"],
                },
            }
            for tool in tools
        ]

    @staticmethod
    def _tool_choice(choice: Any) -> Any:
        if not isinstance(choice, dict):
            return choice
        if choice.get("type") == "tool":
            return {"type": "function", "function": {"name": choice["name"]}}
        return choice

    @staticmethod
    def _messages(system: str, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        converted: list[dict[str, Any]] = [{"role": "system", "content": system}]
        for message in messages:
            role = message["role"]
            content = message.get("content", "")
            if isinstance(content, str):
                converted.append({"role": role, "content": content})
                continue

            blocks = content if isinstance(content, list) else []
            if role == "assistant":
                text = "\n".join(
                    block.get("text", "")
                    for block in blocks
                    if isinstance(block, dict) and block.get("type") == "text"
                ).strip()
                tool_calls = [
                    {
                        "id": block["id"],
                        "type": "function",
                        "function": {
                            "name": block["name"],
                            "arguments": json.dumps(block.get("input", {}), ensure_ascii=False),
                        },
                    }
                    for block in blocks
                    if isinstance(block, dict) and block.get("type") == "tool_use"
                ]
                converted.append(
                    {
                        "role": "assistant",
                        "content": text or None,
                        **({"tool_calls": tool_calls} if tool_calls else {}),
                    }
                )
            elif role == "user":
                tool_results = [
                    block
                    for block in blocks
                    if isinstance(block, dict) and block.get("type") == "tool_result"
                ]
                if tool_results:
                    for block in tool_results:
                        result_text = str(block.get("content", ""))
                        if block.get("is_error"):
                            result_text = f"Tool error: {result_text}"
                        converted.append(
                            {
                                "role": "tool",
                                "tool_call_id": block["tool_use_id"],
                                "content": result_text,
                            }
                        )
                else:
                    text = "\n".join(
                        block.get("text", "")
                        for block in blocks
                        if isinstance(block, dict) and block.get("type") == "text"
                    )
                    converted.append({"role": "user", "content": text})
        return converted

    def create(
        self,
        *,
        model: str,
        system: str,
        max_tokens: int,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        tool_choice: Any = None,
    ) -> Any:
        kwargs: dict[str, Any] = {
            "model": model,
            "messages": self._messages(system, messages),
            "max_completion_tokens": max_tokens,
        }
        converted_tools = self._tools(tools)
        if converted_tools:
            kwargs["tools"] = converted_tools
        if tool_choice is not None:
            kwargs["tool_choice"] = self._tool_choice(tool_choice)

        response = self.client.chat.completions.create(**kwargs)
        message = response.choices[0].message
        content: list[Any] = []
        if message.content:
            content.append(SimpleNamespace(type="text", text=message.content))
        for call in message.tool_calls or []:
            try:
                arguments = json.loads(call.function.arguments or "{}")
            except (TypeError, json.JSONDecodeError):
                arguments = {}
            content.append(
                SimpleNamespace(
                    type="tool_use",
                    id=call.id,
                    name=call.function.name,
                    input=arguments,
                )
            )
        return SimpleNamespace(content=content)


class GroqLLMClient:
    """Expose the agent's tool-loop interface using Groq chat completions."""

    def __init__(self, groq_client: Any):
        self.messages = _Messages(groq_client)
