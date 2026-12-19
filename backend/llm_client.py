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
    reason = None
    if isinstance(body, dict):
        details = body.get("error", body)
        if isinstance(details, dict):
            code = code or details.get("code")
            failed = details.get("failed_generation")
            if isinstance(failed, dict):
                reason = failed.get("reason")
    safe_code = re.sub(r"[^A-Za-z0-9_.-]", "", str(code)) if code else ""
    safe_reason = re.sub(r"[^A-Za-z0-9 .,;:_-]", "", str(reason))[:100] if reason else ""
    if status:
        suffix = f", code={safe_code}" if safe_code else ""
        if safe_reason:
            suffix += f", reason={safe_reason}"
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
        forced_tool_name = (
            tool_choice.get("name")
            if isinstance(tool_choice, dict) and tool_choice.get("type") == "tool"
            else None
        )
        if forced_tool_name:
            schema = next(
                (
                    tool["input_schema"]
                    for tool in (tools or [])
                    if tool.get("name") == forced_tool_name
                ),
                None,
            )
            if schema is None:
                raise ValueError(f"No schema found for forced tool {forced_tool_name}")
            # GPT-OSS 20B supports best-effort JSON-schema mode, but not Groq's
            # strict constrained-decoding mode. Keep this schema non-strict and
            # validate every returned object with Pydantic at the call site.
            kwargs["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": forced_tool_name,
                    "strict": False,
                    "schema": schema,
                },
            }
        elif converted_tools:
            kwargs["tools"] = converted_tools
            # The configured default (GPT-OSS 20B) supports tool use but not
            # parallel tool calls. The agent's safety sequence is serial anyway.
            kwargs["parallel_tool_calls"] = False
        if tool_choice is not None and not forced_tool_name:
            kwargs["tool_choice"] = self._tool_choice(tool_choice)

        response = None
        for attempt, temperature in enumerate((0.2, 0.0)):
            try:
                response = self.client.chat.completions.create(
                    **kwargs,
                    temperature=temperature,
                )
                break
            except Exception as error:
                body = getattr(error, "body", None)
                details = body.get("error", body) if isinstance(body, dict) else {}
                is_tool_use_failure = (
                    getattr(error, "status_code", None) == 400
                    and isinstance(details, dict)
                    and details.get("code") == "tool_use_failed"
                )
                if attempt == 0 and is_tool_use_failure:
                    # Groq documents malformed tool-call generation as retryable;
                    # lower temperature once while retaining the same safety schema.
                    continue
                raise

        if response is None:
            raise RuntimeError("Groq returned no chat completion")
        message = response.choices[0].message
        content: list[Any] = []
        if forced_tool_name:
            try:
                structured = json.loads(message.content or "{}")
            except json.JSONDecodeError as error:
                raise ValueError("Groq returned invalid JSON for a constrained result") from error
            return SimpleNamespace(
                content=[
                    SimpleNamespace(
                        type="tool_use",
                        id=f"structured-{forced_tool_name}",
                        name=forced_tool_name,
                        input=structured,
                    )
                ]
            )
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
