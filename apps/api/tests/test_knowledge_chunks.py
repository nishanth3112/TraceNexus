import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from trace_nexus.db.models import EMBEDDING_DIM, KnowledgeChunk


def unit(i: int) -> list[float]:
    vector = [0.0] * EMBEDDING_DIM
    vector[i] = 1.0
    return vector


def make_chunk(index: int = 0, **overrides: object) -> KnowledgeChunk:
    fields: dict[str, object] = {
        "doc_id": "playbook-sanctions",
        "chunk_index": index,
        "title": "Sanctions screening",
        "source": "Trace Nexus team-written playbook: Sanctions screening",
        "url": None,
        "team_written": True,
        "content": "Block and report.",
        "content_hash": "ab" * 32,
        "token_count": 4,
        "embedding": unit(index),
    }
    return KnowledgeChunk(**(fields | overrides))


def test_embeddings_are_768_dimensional() -> None:
    assert EMBEDDING_DIM == 768


def test_nearest_chunk_comes_first_by_cosine_distance(db: Session) -> None:
    db.add_all([make_chunk(0), make_chunk(1), make_chunk(2)])
    db.flush()
    query = select(KnowledgeChunk.chunk_index).order_by(
        KnowledgeChunk.embedding.cosine_distance(unit(1))
    )
    assert db.scalars(query).first() == 1


def test_a_document_cannot_have_two_chunks_at_one_index(db: Session) -> None:
    db.add_all([make_chunk(0), make_chunk(0)])
    with pytest.raises(IntegrityError):
        db.flush()
