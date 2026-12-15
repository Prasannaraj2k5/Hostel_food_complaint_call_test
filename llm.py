"""Small, provider-agnostic LLM wrapper using plain HTTP requests.

All LLM calls in CallTester go through this module so we can swap providers
(openai, gemini, anthropic, openai_compatible, or fake) using env vars.

Tool-call format differences handled here:
1. OpenAI-style (used by OpenAI, Gemini's OpenAI-compat endpoint, Groq, etc.):
   - Request tools: [{"type": "function", "function": {"name", "description", "parameters"}}]
   - Assistant tool call: message["tool_calls"] = [{"id", "type": "function", "function": {"name", "arguments": "<json string>"}}]
   - Tool result message: {"role": "tool", "tool_call_id": "<id>", "content": "<text>"}
2. Anthropic-style (Messages API):
   - Request tools: [{"name", "description", "input_schema": <json schema>}]
   - Assistant tool call: content blocks inside message["content"], e.g.
     {"type": "tool_use", "id", "name", "input": <dict>}
   - Tool result message: sent as role "user" with a content block:
     {"type": "tool_result", "tool_use_id": "<id>", "content": "<text>"}
"""

from dataclasses import dataclass, field
import json
import logging
import time
from typing import Any

import httpx

from config import PROVIDER_URLS, Settings

logger = logging.getLogger(__name__)


@dataclass
class ToolCall:
    """Normalized representation of a function/tool call returned by an LLM."""

    id: str
    name: str
    arguments: dict[str, Any]
    extra_content: dict[str, Any] | None = None


@dataclass
class LLMResponse:
    """Normalized response from any supported LLM provider."""

    text: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    latency_ms: int = 0
    raw: dict[str, Any] = field(default_factory=dict)


class LLMError(RuntimeError):
    """Raised when an LLM request is misconfigured or fails."""


class LLMClient:
    """Thin client that translates one message format to the chosen provider."""

    def __init__(self, settings: Settings | None = None, timeout_s: float = 30.0) -> None:
        self.settings = settings or Settings.from_env()
        self.timeout_s = timeout_s

    def chat(
        self,
        messages: list[dict[str, Any]],
        system_prompt: str = "",
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.2,
        max_tokens: int = 1024,
    ) -> LLMResponse:
        """Send a chat completion request and return a normalized LLMResponse."""
        provider = self.settings.llm_provider

        if provider == "fake":
            return self._call_fake(messages)

        if not self.settings.llm_api_key:
            raise LLMError(
                f"LLM_API_KEY is required for provider '{provider}'. "
                "Set it in your environment or .env file."
            )

        start = time.perf_counter()
        if provider in ("openai", "gemini", "openai_compatible"):
            response = self._call_openai_compatible(
                messages=messages,
                system_prompt=system_prompt,
                tools=tools,
                temperature=temperature,
                max_tokens=max_tokens,
            )
        elif provider == "anthropic":
            response = self._call_anthropic(
                messages=messages,
                system_prompt=system_prompt,
                tools=tools,
                temperature=temperature,
                max_tokens=max_tokens,
            )
        else:
            raise LLMError(
                f"Unsupported LLM_PROVIDER '{provider}'. "
                "Choose from: openai, gemini, anthropic, openai_compatible, fake."
            )

        response.latency_ms = int((time.perf_counter() - start) * 1000)
        return response

    def _resolve_openai_url(self) -> str:
        provider = self.settings.llm_provider
        if provider == "openai_compatible":
            if not self.settings.llm_base_url:
                raise LLMError("LLM_BASE_URL is required when LLM_PROVIDER=openai_compatible.")
            base = self.settings.llm_base_url.rstrip("/")
            if base.endswith("/chat/completions"):
                return base
            return f"{base}/chat/completions"
        return PROVIDER_URLS[provider]

    def _call_openai_compatible(
        self,
        messages: list[dict[str, Any]],
        system_prompt: str,
        tools: list[dict[str, Any]] | None,
        temperature: float,
        max_tokens: int,
    ) -> LLMResponse:
        url = self._resolve_openai_url()
        formatted_messages: list[dict[str, Any]] = []
        if system_prompt:
            formatted_messages.append({"role": "system", "content": system_prompt})

        for msg in messages:
            formatted_messages.append(_to_openai_message(msg))

        payload: dict[str, Any] = {
            "model": self.settings.llm_model,
            "messages": formatted_messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if tools:
            payload["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": tool["name"],
                        "description": tool.get("description", ""),
                        "parameters": tool.get("parameters", {"type": "object", "properties": {}}),
                    },
                }
                for tool in tools
            ]

        headers = {
            "Authorization": f"Bearer {self.settings.llm_api_key}",
            "Content-Type": "application/json",
        }
        data = _post_json(url, headers=headers, payload=payload, timeout_s=self.timeout_s)

        try:
            choice = data["choices"][0]["message"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError(f"Unexpected OpenAI-compatible response shape: {data}") from exc

        text = choice.get("content") or ""
        tool_calls: list[ToolCall] = []
        for raw_tc in choice.get("tool_calls") or []:
            fn = raw_tc.get("function", {})
            raw_args = fn.get("arguments") or "{}"
            tool_calls.append(
                ToolCall(
                    id=raw_tc.get("id", ""),
                    name=fn.get("name", ""),
                    arguments=_safe_json_loads(raw_args),
                    extra_content=raw_tc.get("extra_content"),
                )
            )
        return LLMResponse(text=text, tool_calls=tool_calls, raw=data)

    def _call_anthropic(
        self,
        messages: list[dict[str, Any]],
        system_prompt: str,
        tools: list[dict[str, Any]] | None,
        temperature: float,
        max_tokens: int,
    ) -> LLMResponse:
        url = PROVIDER_URLS["anthropic"]
        formatted_messages = [_to_anthropic_message(msg) for msg in messages]

        payload: dict[str, Any] = {
            "model": self.settings.llm_model,
            "messages": formatted_messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if system_prompt:
            payload["system"] = system_prompt
        if tools:
            payload["tools"] = [
                {
                    "name": tool["name"],
                    "description": tool.get("description", ""),
                    "input_schema": tool.get("parameters", {"type": "object", "properties": {}}),
                }
                for tool in tools
            ]

        headers = {
            "x-api-key": self.settings.llm_api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        data = _post_json(url, headers=headers, payload=payload, timeout_s=self.timeout_s)

        text_parts: list[str] = []
        tool_calls: list[ToolCall] = []
        for block in data.get("content", []):
            block_type = block.get("type")
            if block_type == "text":
                text_parts.append(block.get("text", ""))
            elif block_type == "tool_use":
                tool_calls.append(
                    ToolCall(
                        id=block.get("id", ""),
                        name=block.get("name", ""),
                        arguments=block.get("input") or {},
                    )
                )

        return LLMResponse(text="\n".join(text_parts).strip(), tool_calls=tool_calls, raw=data)

    def _call_fake(self, messages: list[dict[str, Any]]) -> LLMResponse:
        last_user = ""
        for msg in reversed(messages):
            if msg.get("role") == "user":
                last_user = str(msg.get("content", ""))
                break
        return LLMResponse(
            text=f"[FAKE LLM] Received: {last_user[:80]}",
            tool_calls=[],
            latency_ms=1,
            raw={"provider": "fake"},
        )


def _post_json(
    url: str,
    headers: dict[str, str],
    payload: dict[str, Any],
    timeout_s: float,
    max_retries: int = 3,
    initial_backoff_s: float = 1.0,
) -> dict[str, Any]:
    for attempt in range(max_retries + 1):
        try:
            response = httpx.post(url, headers=headers, json=payload, timeout=timeout_s)
            if response.status_code == 429 and attempt < max_retries:
                retry_after = response.headers.get("Retry-After")
                delay = (
                    float(retry_after)
                    if retry_after and retry_after.replace(".", "", 1).isdigit()
                    else initial_backoff_s * (2**attempt)
                )
                logger.warning(
                    "Rate limited (HTTP 429) by %s; retrying in %.1fs (attempt %d/%d).",
                    url,
                    delay,
                    attempt + 1,
                    max_retries,
                )
                time.sleep(delay)
                continue
            response.raise_for_status()
            return response.json()
        except httpx.HTTPStatusError as exc:
            body = exc.response.text[:500]
            raise LLMError(f"HTTP {exc.response.status_code} from {url}: {body}") from exc
        except httpx.HTTPError as exc:
            raise LLMError(f"Network error calling {url}: {exc}") from exc

    raise LLMError(f"Exceeded {max_retries} retries after HTTP 429 from {url}")


def _safe_json_loads(raw_text: str | dict[str, Any]) -> dict[str, Any]:
    if isinstance(raw_text, dict):
        return raw_text
    try:
        parsed = json.loads(raw_text)
        return parsed if isinstance(parsed, dict) else {"value": parsed}
    except json.JSONDecodeError:
        return {"raw_arguments": raw_text}


def _to_openai_message(msg: dict[str, Any]) -> dict[str, Any]:
    role = msg["role"]
    if role == "tool":
        return {
            "role": "tool",
            "tool_call_id": msg.get("tool_call_id", ""),
            "content": str(msg.get("content", "")),
        }

    out: dict[str, Any] = {"role": role, "content": msg.get("content", "")}
    if role == "assistant" and msg.get("tool_calls"):
        serialized_calls = []
        for tc in msg["tool_calls"]:
            item = {
                "id": tc["id"],
                "type": "function",
                "function": {
                    "name": tc["name"],
                    "arguments": json.dumps(tc.get("arguments", {})),
                },
            }
            if tc.get("extra_content") is not None:
                item["extra_content"] = tc["extra_content"]
            serialized_calls.append(item)
        out["tool_calls"] = serialized_calls
    return out


def _to_anthropic_message(msg: dict[str, Any]) -> dict[str, Any]:
    role = msg["role"]
    if role == "tool":
        return {
            "role": "user",
            "content": [
                {
                    "type": "tool_result",
                    "tool_use_id": msg.get("tool_call_id", ""),
                    "content": str(msg.get("content", "")),
                }
            ],
        }

    if role == "assistant" and msg.get("tool_calls"):
        blocks: list[dict[str, Any]] = []
        if msg.get("content"):
            blocks.append({"type": "text", "text": msg["content"]})
        for tc in msg["tool_calls"]:
            blocks.append(
                {
                    "type": "tool_use",
                    "id": tc["id"],
                    "name": tc["name"],
                    "input": tc.get("arguments", {}),
                }
            )
        return {"role": "assistant", "content": blocks}

    return {"role": role, "content": msg.get("content", "")}
