import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
import pytest

from trace_nexus.llm import providers
from trace_nexus.llm.catalog import GEMINI, LLAMA, QWEN
from trace_nexus.llm.providers import ProviderError, ProviderResult, call_model

FIXTURES = Path(__file__).parent / "fixtures" / "llm"
SCHEMA = {"type": "object", "properties": {"summary": {"type": "string"}}}
MESSAGES = [
    {"role": "system", "content": "You are an analyst."},
    {"role": "user", "content": "Summarize."},
    {"role": "assistant", "content": "{}"},
    {"role": "user", "content": "Again."},
]


def fixture(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES / name).read_text())


@pytest.fixture
def serve(monkeypatch: pytest.MonkeyPatch) -> Any:
    """serve(response) answers every request with it; returns the list of requests seen."""

    def install(response: httpx.Response | Exception) -> list[httpx.Request]:
        seen: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(request)
            if isinstance(response, Exception):
                raise response
            return response

        monkeypatch.setattr(
            providers, "_http", httpx.Client(transport=httpx.MockTransport(handler))
        )
        monkeypatch.setattr(providers.settings, "gemini_api_key", "g-key")
        monkeypatch.setattr(providers.settings, "openrouter_api_key", "or-key")
        return seen

    return install


def test_gemini_request_and_result(serve: Any) -> None:
    seen = serve(httpx.Response(200, json=fixture("gemini_ok.json")))
    result = call_model(GEMINI, MESSAGES, SCHEMA)

    # Thinking tokens are billed as output.
    assert result == ProviderResult('{"summary": "ok", "score": 3}', 120, 214)
    assert result.cost_usd is None  # Gemini doesn't report a cost
    request = seen[0]
    assert request.url.path.endswith("/models/gemini-3.5-flash-lite:generateContent")
    assert request.headers["x-goog-api-key"] == "g-key"
    body = json.loads(request.content)
    assert body["systemInstruction"] == {"parts": [{"text": "You are an analyst."}]}
    assert [c["role"] for c in body["contents"]] == ["user", "model", "user"]
    config = body["generationConfig"]
    assert config["maxOutputTokens"] == 1712
    assert config["thinkingConfig"] == {"thinkingLevel": "low"}
    assert config["responseMimeType"] == "application/json"
    assert config["responseJsonSchema"] == SCHEMA


def test_gemini_reply_without_thinking_counts_only_answer_tokens(serve: Any) -> None:
    serve(httpx.Response(200, json=fixture("gemini_no_thinking.json")))
    assert call_model(GEMINI, MESSAGES, SCHEMA) == ProviderResult(
        '{"summary": "ok", "score": 3}', 51, 45
    )


def test_gemini_cut_off_by_max_tokens_is_invalid_output(serve: Any) -> None:
    serve(httpx.Response(200, json=fixture("gemini_max_tokens.json")))
    with pytest.raises(ProviderError) as raised:
        call_model(GEMINI, MESSAGES, SCHEMA)
    assert raised.value.code == "invalid_output"
    assert (raised.value.input_tokens, raised.value.output_tokens) == (120, 1712)


def test_openrouter_request_and_result(serve: Any) -> None:
    seen = serve(httpx.Response(200, json=fixture("openrouter_ok.json")))
    result = call_model(LLAMA, MESSAGES, SCHEMA)

    # OpenRouter reports what the routed provider charged, which can exceed the list price.
    assert result == ProviderResult('{"summary": "ok", "score": 3}', 150, 12, Decimal("0.00009798"))
    request = seen[0]
    assert str(request.url) == "https://openrouter.ai/api/v1/chat/completions"
    assert request.headers["authorization"] == "Bearer or-key"
    body = json.loads(request.content)
    assert body["model"] == "meta-llama/llama-3.3-70b-instruct"
    assert body["max_tokens"] == 800
    assert body["response_format"] == {"type": "json_object"}
    system = body["messages"][0]
    assert system["role"] == "system"
    assert system["content"].startswith("You are an analyst.")
    assert json.dumps(SCHEMA) in system["content"]
    assert "reasoning" not in body
    assert "/no_think" not in system["content"]


def test_qwen_runs_without_thinking(serve: Any) -> None:
    seen = serve(httpx.Response(200, json=fixture("openrouter_ok.json")))
    call_model(QWEN, MESSAGES, SCHEMA)
    body = json.loads(seen[0].content)
    assert body["reasoning"] == {"enabled": False}
    assert body["messages"][0]["content"].endswith("/no_think")


def test_openrouter_error_in_a_200_body_is_a_server_error(serve: Any) -> None:
    serve(httpx.Response(200, json=fixture("openrouter_error_body.json")))
    with pytest.raises(ProviderError) as raised:
        call_model(QWEN, MESSAGES, SCHEMA)
    assert raised.value.code == "server_error"


def test_a_200_body_that_is_not_json_is_a_server_error(serve: Any) -> None:
    serve(httpx.Response(200, text="<html>"))
    for model in (GEMINI, QWEN):
        with pytest.raises(ProviderError) as raised:
            call_model(model, MESSAGES, SCHEMA)
        assert raised.value.code == "server_error"
        assert str(raised.value) == f"{model.id}: body is not JSON"


def test_a_200_json_body_that_is_not_an_object_is_a_server_error(serve: Any) -> None:
    serve(httpx.Response(200, json=["not", "an", "object"]))
    for model in (GEMINI, QWEN):
        with pytest.raises(ProviderError) as raised:
            call_model(model, MESSAGES, SCHEMA)
        assert raised.value.code == "server_error"


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (429, "rate_limited"),
        (500, "server_error"),
        (503, "server_error"),
        (401, "auth_error"),
        (402, "auth_error"),
        (403, "auth_error"),
        (400, "request_error"),
        (404, "request_error"),
        (422, "request_error"),
    ],
)
def test_http_errors_map_to_codes(serve: Any, status: int, code: str) -> None:
    serve(httpx.Response(status, json={"error": {"message": "nope"}}))
    for model in (GEMINI, QWEN):
        with pytest.raises(ProviderError) as raised:
            call_model(model, MESSAGES, SCHEMA)
        assert raised.value.code == code


def test_timeouts_and_connection_errors(serve: Any) -> None:
    serve(httpx.ReadTimeout("slow"))
    with pytest.raises(ProviderError) as raised:
        call_model(LLAMA, MESSAGES, SCHEMA)
    assert raised.value.code == "timeout"

    serve(httpx.ConnectError("down"))
    with pytest.raises(ProviderError) as raised:
        call_model(LLAMA, MESSAGES, SCHEMA)
    assert raised.value.code == "server_error"


def test_error_messages_never_include_keys(serve: Any) -> None:
    serve(httpx.Response(401, text="bad key g-key"))
    with pytest.raises(ProviderError) as raised:
        call_model(GEMINI, MESSAGES, SCHEMA)
    assert "g-key" not in str(raised.value)
