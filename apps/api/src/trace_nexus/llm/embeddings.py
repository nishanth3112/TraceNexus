"""gemini-embedding-001 for the RAG knowledge base, called directly (not through complete()).

Embeddings aren't completions: they aren't routed, budgeted or logged to agent_executions. With
LLM_MODE=mock they are hashed bag-of-words vectors, so mock runs and tests need no network or key.
"""

import hashlib
import math
import re

import httpx

from trace_nexus.config import settings
from trace_nexus.db.models import EMBEDDING_DIM

MODEL = "models/gemini-embedding-001"
URL = f"https://generativelanguage.googleapis.com/v1beta/{MODEL}:batchEmbedContents"
BATCH_SIZE = 100  # requests per batchEmbedContents call

_http = httpx.Client(timeout=30.0)


class EmbeddingError(Exception):
    pass


def _normalize(vector: list[float]) -> list[float]:
    length = math.sqrt(sum(x * x for x in vector)) or 1.0
    return [x / length for x in vector]


def _mock(text: str) -> list[float]:
    vector = [0.0] * EMBEDDING_DIM
    for word in re.findall(r"[a-z0-9]+", text.lower()):
        digest = hashlib.sha256(word.encode()).digest()
        vector[int.from_bytes(digest[:4], "big") % EMBEDDING_DIM] += 1.0
    return _normalize(vector)


def _live(texts: list[str], task_type: str) -> list[list[float]]:
    requests = [
        {
            "model": MODEL,
            "content": {"parts": [{"text": text}]},
            "taskType": task_type,
            "outputDimensionality": EMBEDDING_DIM,
        }
        for text in texts
    ]
    try:
        response = _http.post(
            URL, headers={"x-goog-api-key": settings.gemini_api_key}, json={"requests": requests}
        )
    except httpx.HTTPError as exc:
        raise EmbeddingError(f"embedding call failed: {type(exc).__name__}") from exc
    if response.status_code != 200:
        raise EmbeddingError(f"embedding call failed: HTTP {response.status_code}")
    try:  # a proxy's HTML page or a cut-off body can still arrive as a 200
        items = response.json()["embeddings"]
    except (ValueError, KeyError, TypeError) as exc:
        raise EmbeddingError("embedding call failed: no embeddings in the reply") from exc
    # Below 3,072 dimensions Gemini's vectors aren't unit length; cosine search wants them to be.
    return [_normalize(item["values"]) for item in items]


def _embed(texts: list[str], task_type: str) -> list[list[float]]:
    if settings.llm_mode == "mock":
        return [_mock(text) for text in texts]
    vectors: list[list[float]] = []
    for start in range(0, len(texts), BATCH_SIZE):
        vectors += _live(texts[start : start + BATCH_SIZE], task_type)
    return vectors


def embed_documents(texts: list[str]) -> list[list[float]]:
    return _embed(texts, "RETRIEVAL_DOCUMENT")


def embed_query(text: str) -> list[float]:
    return _embed([text], "RETRIEVAL_QUERY")[0]
