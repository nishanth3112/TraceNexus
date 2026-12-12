import json
import math
from typing import Any

import httpx
import pytest

from trace_nexus.llm import embeddings
from trace_nexus.llm.embeddings import EmbeddingError, embed_documents, embed_query


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def norm(v: list[float]) -> float:
    return math.sqrt(sum(x * x for x in v))


def test_mock_embeddings_are_deterministic_unit_vectors() -> None:
    [a] = embed_documents(["Block property of SDN-listed persons"])
    assert len(a) == 768
    assert norm(a) == pytest.approx(1.0)
    assert embed_documents(["Block property of SDN-listed persons"]) == [a]


def test_mock_embeddings_rank_shared_words_closer() -> None:
    query = embed_query("address poisoning lookalike addresses")
    poisoning, sanctions = embed_documents(
        ["Address poisoning sends dust from lookalike addresses.", "Block SDN property."]
    )
    assert cosine(query, poisoning) > cosine(query, sanctions)


@pytest.fixture
def live(monkeypatch: pytest.MonkeyPatch) -> Any:
    def install(handler: Any) -> list[dict]:
        bodies: list[dict] = []

        def wrapped(request: httpx.Request) -> httpx.Response:
            bodies.append(json.loads(request.content))
            assert request.headers["x-goog-api-key"] == "g-key"
            return handler(request)

        monkeypatch.setattr(
            embeddings, "_http", httpx.Client(transport=httpx.MockTransport(wrapped))
        )
        monkeypatch.setattr(embeddings.settings, "llm_mode", "live")
        monkeypatch.setattr(embeddings.settings, "gemini_api_key", "g-key")
        return bodies

    return install


def echo_embeddings(request: httpx.Request) -> httpx.Response:
    count = len(json.loads(request.content)["requests"])
    return httpx.Response(200, json={"embeddings": [{"values": [3.0, 4.0] + [0.0] * 766}] * count})


def test_live_documents_are_batched_and_normalized(live: Any) -> None:
    bodies = live(echo_embeddings)
    vectors = embed_documents([f"chunk {i}" for i in range(150)])

    assert len(vectors) == 150
    assert vectors[0][:2] == pytest.approx([0.6, 0.8])  # normalized: 768 < 3072 dims aren't
    assert [len(b["requests"]) for b in bodies] == [100, 50]
    first = bodies[0]["requests"][0]
    assert first == {
        "model": "models/gemini-embedding-001",
        "content": {"parts": [{"text": "chunk 0"}]},
        "taskType": "RETRIEVAL_DOCUMENT",
        "outputDimensionality": 768,
    }


def test_live_query_uses_the_query_task_type(live: Any) -> None:
    bodies = live(echo_embeddings)
    embed_query("sanctions")
    assert bodies[0]["requests"][0]["taskType"] == "RETRIEVAL_QUERY"


@pytest.mark.parametrize("status", [400, 429, 500])
def test_live_errors_raise_without_the_body(live: Any, status: int) -> None:
    live(lambda request: httpx.Response(status, text="echo g-key"))
    with pytest.raises(EmbeddingError) as raised:
        embed_query("x")
    assert "g-key" not in str(raised.value)
    assert str(status) in str(raised.value)


@pytest.mark.parametrize(
    "reply",
    [httpx.Response(200, text="<html>"), httpx.Response(200, json={"error": "no embeddings"})],
)
def test_a_200_reply_without_embeddings_raises(live: Any, reply: httpx.Response) -> None:
    live(lambda request: reply)
    with pytest.raises(EmbeddingError, match="no embeddings in the reply"):
        embed_query("x")
