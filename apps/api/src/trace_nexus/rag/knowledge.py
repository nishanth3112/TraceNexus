"""The RAG knowledge base: markdown documents in data/knowledge, chunked and embedded in pgvector.

Ingest, from the repo root:
    uv run python -m trace_nexus.rag.knowledge ingest [--dir data/knowledge]

Each document starts with front matter (doc_id, title, source, url, team_written). `source` is
what a citation shows, so team-written text must say so there. Ingest is idempotent: unchanged
documents are skipped, changed ones re-embedded, and documents no longer on disk removed.
"""

import argparse
import hashlib
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from trace_nexus.config import settings
from trace_nexus.db.models import KnowledgeChunk
from trace_nexus.db.session import SessionLocal
from trace_nexus.llm.embeddings import embed_documents, embed_query
from trace_nexus.rag.chunking import chunk_text, estimate_tokens

_session: Callable[[], AbstractContextManager[Session]] = SessionLocal


@dataclass(frozen=True)
class Document:
    doc_id: str
    title: str
    source: str
    url: str | None
    team_written: bool
    body: str
    content_hash: str


@dataclass(frozen=True)
class IngestResult:
    documents: int
    chunks_written: int
    skipped: int  # unchanged documents
    removed: int  # documents no longer on disk
    total_chunks: int


def parse_document(path: Path) -> Document:
    text = path.read_text(encoding="utf-8")
    _, header, body = text.split("---\n", 2)
    meta = dict(
        line.split(": ", 1) if ": " in line else (line.rstrip(":"), "")
        for line in header.splitlines()
    )
    return Document(
        doc_id=meta["doc_id"],
        title=meta["title"],
        source=meta["source"],
        url=meta.get("url") or None,
        team_written=meta["team_written"] == "true",
        body=body.strip(),
        content_hash=hashlib.sha256(text.encode()).hexdigest(),
    )


def _chunks(doc: Document) -> list[KnowledgeChunk]:
    texts = chunk_text(doc.body)
    # The title goes into the embedded text too, so a chunk keeps its document's topic.
    vectors = embed_documents([f"{doc.title}\n\n{text}" for text in texts])
    return [
        KnowledgeChunk(
            doc_id=doc.doc_id,
            chunk_index=index,
            title=doc.title,
            source=doc.source,
            url=doc.url,
            team_written=doc.team_written,
            content=text,
            content_hash=doc.content_hash,
            token_count=estimate_tokens(text),
            embedding=vector,
        )
        for index, (text, vector) in enumerate(zip(texts, vectors, strict=True))
    ]


def ingest(directory: Path) -> IngestResult:
    docs = [parse_document(path) for path in sorted(directory.rglob("*.md"))]
    ids = [doc.doc_id for doc in docs]
    if len(set(ids)) != len(ids):
        raise ValueError(f"duplicate doc_id in {directory}")
    written = skipped = 0
    with _session() as session:
        stored = dict(
            session.execute(
                select(KnowledgeChunk.doc_id, KnowledgeChunk.content_hash).distinct()
            ).all()
        )
        for doc in docs:
            if stored.get(doc.doc_id) == doc.content_hash:
                skipped += 1
                continue
            session.execute(delete(KnowledgeChunk).where(KnowledgeChunk.doc_id == doc.doc_id))
            chunks = _chunks(doc)
            session.add_all(chunks)
            written += len(chunks)
        gone = set(stored) - set(ids)
        session.execute(delete(KnowledgeChunk).where(KnowledgeChunk.doc_id.in_(gone)))
        session.commit()
        total = session.scalar(select(func.count()).select_from(KnowledgeChunk)) or 0
    return IngestResult(len(docs), written, skipped, len(gone), total)


def search(query: str, k: int = 4) -> list[KnowledgeChunk]:
    """The k chunks closest to `query` by cosine distance."""
    vector = embed_query(query)
    with _session() as session:
        statement = (
            select(KnowledgeChunk)
            .order_by(KnowledgeChunk.embedding.cosine_distance(vector))
            .limit(k)
        )
        return list(session.scalars(statement))


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m trace_nexus.rag.knowledge")
    parser.add_argument("command", choices=["ingest"])
    parser.add_argument("--dir", type=Path, default=settings.knowledge_dir)
    args = parser.parse_args()
    result = ingest(args.dir)
    print(
        f"{result.documents} documents: {result.chunks_written} chunks written, "
        f"{result.skipped} unchanged, {result.removed} removed; {result.total_chunks} chunks stored"
    )


if __name__ == "__main__":
    main()
