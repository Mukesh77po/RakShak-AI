"""OpenAI-compatible chat-completions adapters for Gemini and Groq."""

import json
import logging
import os
import re
from types import SimpleNamespace
from typing import Any

from privacy import redact_sensitive_text

logger = logging.getLogger(__name__)


def provider_error_summary(error: Exception, provider: str = "AI") -> str:
    """Expose safe provider status/code diagnostics, never headers or credentials."""
    status = getattr(error, "status_code", None)
    code = getattr(error, "code", None)
    body = getattr(error, "body", None)
    reason = None
    message = None
    if isinstance(body, dict):
        details = body.get("error", body)
        if isinstance(details, dict):
            code = code or details.get("code")
            message = details.get("message")
            failed = details.get("failed_generation")
            if isinstance(failed, dict):
                reason = failed.get("reason")
    safe_code = re.sub(r"[^A-Za-z0-9_.-]", "", str(code)) if code else ""
    safe_reason = re.sub(r"[^A-Za-z0-9 .,;:_-]", "", str(reason))[:100] if reason else ""
    safe_message = ""
    if message:
        message_text = redact_sensitive_text(re.sub(r"\s+", " ", str(message)).strip())
        for key_name in ("GEMINI_API_KEY", "GROQ_API_KEY", "SERPAPI_KEY", "SARVAM_API_KEY"):
            secret = os.getenv(key_name)
            if secret:
                message_text = message_text.replace(secret, "[redacted]")
        message_text = re.sub(
            r"\b[A-Za-z0-9._+-]+@[A-Za-z0-9.-]+\b",
            "[redacted-vpa]",
            message_text,
        )
        message_text = re.sub(
            r"\b(?:AIza[0-9A-Za-z_-]{16,}|gsk_[0-9A-Za-z_-]+)\b",
            "[redacted]",
            message_text,
        )
        safe_message = re.sub(r"[^A-Za-z0-9 _.,;:()/'\"=-]", "", message_text)[:140]
    safe_provider = re.sub(r"[^A-Za-z0-9_-]", "", provider) or "AI"
    if status:
        suffix = f", code={safe_code}" if safe_code else ""
        if safe_reason:
            suffix += f", reason={safe_reason}"
        if safe_message:
            suffix += f", message={safe_message}"
        return f"{safe_provider} request failed (HTTP {status}{suffix})"
    return f"{safe_provider} request failed ({type(error).__name__})"


class _Messages:
    def __init__(
        self,
        client: Any,
        provider: str,
        max_tokens_parameter: str,
        fallback_models: tuple[str, ...] = (),
    ):
        self.client = client
        self.provider = provider
        self.max_tokens_parameter = max_tokens_parameter
        self.fallback_models = fallback_models

    @staticmethod
    def _retryable_gemini_error(error: Exception) -> bool:
        status = getattr(error, "status_code", None)
        if status in {400, 404, 408, 429, 500, 502, 503, 504}:
            return True
        return type(error).__name__ in {
            "APITimeoutError",
            "APIConnectionError",
            "ConnectError",
            "ReadTimeout",
            "TimeoutError",
        }

    @staticmethod
    def _gemini_schema(schema: Any) -> Any:
        """Drop JSON Schema keywords not supported by Gemini function declarations."""
        if isinstance(schema, list):
            return [_Messages._gemini_schema(item) for item in schema]
        if isinstance(schema, dict):
            return {
                key: _Messages._gemini_schema(value)
                for key, value in schema.items()
                if key not in {"additionalProperties", "$schema"}
            }
        return schema

    def _tools(self, tools: list[dict[str, Any]] | None) -> list[dict[str, Any]] | None:
        if not tools:
            return None
        return [
            {
                "type": "function",
                "function": {
                    "name": tool["name"],
                    "description": tool.get("description", ""),
                    "parameters": (
                        self._gemini_schema(tool["input_schema"])
                        if self.provider == "gemini"
                        else tool["input_schema"]
                    ),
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

    def _messages(self, system: str, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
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
                        **(
                            {"extra_content": block["extra_content"]}
                            if self.provider == "gemini" and block.get("extra_content")
                            else {}
                        ),
                    }
                    for block in blocks
                    if isinstance(block, dict) and block.get("type") == "tool_use"
                ]
                assistant_message: dict[str, Any] = {"role": "assistant"}
                if text:
                    assistant_message["content"] = text
                elif self.provider != "gemini":
                    assistant_message["content"] = None
                elif not tool_calls:
                    assistant_message["content"] = ""
                if tool_calls:
                    assistant_message["tool_calls"] = tool_calls
                converted.append(assistant_message)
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
            self.max_tokens_parameter: max_tokens,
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
            # Use best-effort JSON-schema mode across providers and validate every
            # returned object with Pydantic at the call site.
            kwargs["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": forced_tool_name,
                    "strict": False,
                    "schema": (
                        self._gemini_schema(schema)
                        if self.provider == "gemini"
                        else schema
                    ),
                },
            }
        elif converted_tools:
            kwargs["tools"] = converted_tools
            if self.provider == "groq":
                # GPT-OSS 20B supports tool use but not parallel tool calls.
                kwargs["parallel_tool_calls"] = False
        if tool_choice is not None and not forced_tool_name:
            kwargs["tool_choice"] = self._tool_choice(tool_choice)

        response = None
        last_retryable_error = None
        models_to_try = [model]
        if self.provider == "gemini":
            models_to_try.extend(
                fallback for fallback in self.fallback_models if fallback and fallback != model
            )
            kwargs["reasoning_effort"] = "low"

        for model_index, candidate_model in enumerate(models_to_try):
            retry_next_model = False
            for attempt, temperature in enumerate((0.2, 0.0)):
                try:
                    call_kwargs = dict(kwargs)
                    call_kwargs["model"] = candidate_model
                    response = self.client.chat.completions.create(
                        **call_kwargs,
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
                    if self.provider == "groq" and attempt == 0 and is_tool_use_failure:
                        # Retry a malformed function call once at a lower temperature.
                        continue
                    if (
                        self.provider == "gemini"
                        and model_index < len(models_to_try) - 1
                        and self._retryable_gemini_error(error)
                    ):
                        last_retryable_error = error
                        retry_next_model = True
                        logger.warning(
                            "Gemini model %s failed (%s); trying fallback %s",
                            candidate_model,
                            type(error).__name__,
                            models_to_try[model_index + 1],
                        )
                        break
                    raise
            if response is not None:
                break
            if not retry_next_model:
                break

        if response is None:
            if last_retryable_error is not None:
                raise last_retryable_error
            raise RuntimeError("LLM provider returned no chat completion")
        message = response.choices[0].message
        content: list[Any] = []
        if forced_tool_name:
            try:
                structured = json.loads(message.content or "{}")
            except json.JSONDecodeError as error:
                raise ValueError("LLM provider returned invalid JSON for a constrained result") from error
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
            extra_content = getattr(call, "extra_content", None)
            if extra_content is None:
                extra_content = getattr(call, "model_extra", None)
                if isinstance(extra_content, dict):
                    extra_content = extra_content.get("extra_content")
            if extra_content is None and hasattr(call, "model_dump"):
                extra_content = call.model_dump(exclude_none=True).get("extra_content")
            content.append(
                SimpleNamespace(
                    type="tool_use",
                    id=call.id,
                    name=call.function.name,
                    input=arguments,
                    **({"extra_content": extra_content} if isinstance(extra_content, dict) else {}),
                )
            )
        return SimpleNamespace(content=content)


class GroqLLMClient:
    """Expose the agent's tool-loop interface using Groq chat completions."""

    def __init__(self, groq_client: Any):
        self.messages = _Messages(
            groq_client,
            provider="groq",
            max_tokens_parameter="max_completion_tokens",
        )


class GeminiLLMClient:
    """Use Google's Gemini API through its documented OpenAI-compatible endpoint."""

    def __init__(
        self,
        openai_client: Any,
        fallback_models: tuple[str, ...] = (),
    ):
        self.messages = _Messages(
            openai_client,
            provider="gemini",
            max_tokens_parameter="max_tokens",
            fallback_models=fallback_models,
        )
