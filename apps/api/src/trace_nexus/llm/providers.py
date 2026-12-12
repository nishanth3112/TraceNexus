"""One HTTP call to Gemini or OpenRouter. No retries here: the gateway owns those.

Errors carry a code (rate_limited, server_error, timeout, auth_error, request_error,
invalid_output) and never the response body, which could echo a key.
"""

import json
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

import httpx

from trace_nexus.config import settings
from trace_nexus.llm.catalog import QWEN, Model

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
GEMINI_THINKING_LEVEL = "low"  # Gemini 3 sets thinking by level, not by token budget

_http = httpx.Client(timeout=30.0)


@dataclass(frozen=True)
class ProviderResult:
    text: str
    input_tokens: int
    output_tokens: int
    cost_usd: Decimal | None = None  # what the provider says it charged, when it says


class ProviderError(Exception):
    def __init__(self, code: str, message: str, input_tokens: int = 0, output_tokens: int = 0):
        super().__init__(message)
        self.code = code
        self.input_tokens, self.output_tokens = input_tokens, output_tokens


def _status_code(status: int) -> str:
    if status == 429:
        return "rate_limited"
    if status in (401, 402, 403):
        return "auth_error"
    # Any other 4xx (a retired model's 404, a rejected body's 400): retrying can't help.
    return "request_error" if 400 <= status < 500 else "server_error"


def _post(model: Model, url: str, headers: dict[str, str], body: dict[str, Any]) -> dict[str, Any]:
    try:
        response = _http.post(url, headers=headers, json=body)
    except httpx.TimeoutException as exc:
        raise ProviderError("timeout", f"{model.id}: timed out") from exc
    except httpx.TransportError as exc:
        raise ProviderError("server_error", f"{model.id}: {type(exc).__name__}") from exc
    if response.status_code != 200:
        code = _status_code(response.status_code)
        raise ProviderError(code, f"{model.id}: HTTP {response.status_code}")
    try:  # a proxy's HTML error page or a cut-off body can still arrive as a 200
        data = response.json()
    except ValueError as exc:
        raise ProviderError("server_error", f"{model.id}: body is not JSON") from exc
    if not isinstance(data, dict):
        raise ProviderError("server_error", f"{model.id}: body is not JSON")
    return data


def _call_gemini(model: Model, messages: list[dict[str, str]], schema: dict) -> ProviderResult:
    system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
    contents = [
        {"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]}
        for m in messages
        if m["role"] != "system"
    ]
    body: dict[str, Any] = {
        "contents": contents,
        "generationConfig": {
            "maxOutputTokens": model.max_output_tokens,
            "thinkingConfig": {"thinkingLevel": GEMINI_THINKING_LEVEL},
            "responseMimeType": "application/json",
            "responseJsonSchema": schema,
        },
    }
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}
    data = _post(
        model,
        GEMINI_URL.format(model=model.id),
        {"x-goog-api-key": settings.gemini_api_key},
        body,
    )
    usage = data.get("usageMetadata", {})
    input_tokens = usage.get("promptTokenCount", 0)
    output_tokens = usage.get("candidatesTokenCount", 0) + usage.get("thoughtsTokenCount", 0)
    candidates = data.get("candidates") or [{}]
    parts = candidates[0].get("content", {}).get("parts", [])
    text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    if not text:
        reason = candidates[0].get("finishReason", "no candidates")
        raise ProviderError(
            "invalid_output", f"{model.id}: empty ({reason})", input_tokens, output_tokens
        )
    return ProviderResult(text, input_tokens, output_tokens)


def _call_openrouter(model: Model, messages: list[dict[str, str]], schema: dict) -> ProviderResult:
    instruction = "Reply with only a JSON object that matches this JSON Schema:\n" + json.dumps(
        schema
    )
    if model == QWEN:
        instruction += "\n/no_think"  # Qwen3's switch for non-thinking mode
    system = "\n\n".join([m["content"] for m in messages if m["role"] == "system"] + [instruction])
    body: dict[str, Any] = {
        "model": model.id,
        "messages": [{"role": "system", "content": system}]
        + [m for m in messages if m["role"] != "system"],
        "max_tokens": model.max_output_tokens,
        "response_format": {"type": "json_object"},
    }
    if model == QWEN:
        body["reasoning"] = {"enabled": False}
    data = _post(
        model,
        OPENROUTER_URL,
        {"Authorization": f"Bearer {settings.openrouter_api_key}"},
        body,
    )
    if "error" in data:
        raise ProviderError("server_error", f"{model.id}: error in response body")
    usage = data.get("usage") or {}
    input_tokens = usage.get("prompt_tokens", 0)
    output_tokens = usage.get("completion_tokens", 0)
    text = ((data.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
    if not text:
        raise ProviderError("invalid_output", f"{model.id}: empty", input_tokens, output_tokens)
    # OpenRouter routes to whichever upstream is available, at that upstream's price.
    cost = usage.get("cost")
    reported = Decimal(str(cost)) if cost is not None else None
    return ProviderResult(text, input_tokens, output_tokens, reported)


def call_model(model: Model, messages: list[dict[str, str]], schema: dict) -> ProviderResult:
    """One request to `model`, asking for JSON matching the JSON Schema `schema`."""
    if model.provider == "google":
        return _call_gemini(model, messages, schema)
    return _call_openrouter(model, messages, schema)
