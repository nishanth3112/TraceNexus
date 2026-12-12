import contextlib
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from trace_nexus.db.models import KnowledgeChunk
from trace_nexus.rag import knowledge
from trace_nexus.rag.chunking import MAX_TOKENS, chunk_text, estimate_tokens
from trace_nexus.rag.knowledge import ingest, parse_document, search

REPO_KNOWLEDGE = Path(__file__).parents[3] / "data" / "knowledge"


def doc(doc_id: str, body: str, team_written: str = "true") -> str:
    return (
        f"---\ndoc_id: {doc_id}\ntitle: Title {doc_id}\nsource: Source {doc_id}\n"
        f"url: https://example.org/{doc_id}\nteam_written: {team_written}\n---\n\n{body}\n"
    )


@pytest.fixture(autouse=True)
def rolled_back(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(knowledge, "_session", lambda: contextlib.nullcontext(db))


def test_short_text_is_one_chunk() -> None:
    assert chunk_text("One paragraph.\n\nAnother one.") == ["One paragraph.\n\nAnother one."]


def test_chunks_stay_under_the_limit_and_overlap() -> None:
    paragraphs = [f"Paragraph {i} " + "word " * 120 for i in range(12)]
    chunks = chunk_text("\n\n".join(paragraphs))
    assert len(chunks) > 1
    assert all(estimate_tokens(c) <= MAX_TOKENS for c in chunks)
    assert chunks[0].split()[-10:] == chunks[1].split()[:10]  # the tail is carried over


def test_a_paragraph_longer_than_a_chunk_is_split() -> None:
    chunks = chunk_text("word " * 2000)
    assert len(chunks) >= 5
    assert all(estimate_tokens(c) <= MAX_TOKENS for c in chunks)


def test_front_matter_is_parsed(tmp_path: Path) -> None:
    path = tmp_path / "a.md"
    path.write_text(doc("ofac-faq", "Body text.", team_written="false"))
    parsed = parse_document(path)
    assert (parsed.doc_id, parsed.title, parsed.source, parsed.url) == (
        "ofac-faq",
        "Title ofac-faq",
        "Source ofac-faq",
        "https://example.org/ofac-faq",
    )
    assert parsed.team_written is False
    assert parsed.body == "Body text."


def test_ingest_writes_chunks_and_skips_unchanged_documents(tmp_path: Path, db: Session) -> None:
    (tmp_path / "a.md").write_text(doc("a", "Sanctions screening blocks SDN property."))
    (tmp_path / "b.md").write_text(doc("b", "Address poisoning uses lookalike addresses."))

    first = ingest(tmp_path)
    assert (first.documents, first.chunks_written, first.skipped) == (2, 2, 0)
    assert first.total_chunks == 2
    again = ingest(tmp_path)
    assert (again.chunks_written, again.skipped) == (0, 2)
    assert len(db.scalars(select(KnowledgeChunk)).all()) == 2


def test_ingest_replaces_changed_and_removes_deleted_documents(tmp_path: Path, db: Session) -> None:
    (tmp_path / "a.md").write_text(doc("a", "Old text."))
    (tmp_path / "b.md").write_text(doc("b", "Gone soon."))
    ingest(tmp_path)
    (tmp_path / "a.md").write_text(doc("a", "New text."))
    (tmp_path / "b.md").unlink()

    result = ingest(tmp_path)
    assert (result.chunks_written, result.removed) == (1, 1)
    assert [c.content for c in db.scalars(select(KnowledgeChunk))] == ["New text."]


def test_search_returns_the_closest_chunks_first(tmp_path: Path) -> None:
    (tmp_path / "a.md").write_text(doc("a", "Wallet drainer phishing signatures and approvals."))
    (tmp_path / "b.md").write_text(doc("b", "Sanctions screening against the SDN list."))
    ingest(tmp_path)
    [top, *_] = search("drainer phishing approvals", k=2)
    assert top.doc_id == "a"


def test_the_repo_knowledge_base_ingests(db: Session) -> None:
    result = ingest(REPO_KNOWLEDGE)
    assert result.documents >= 11  # OFAC FAQ paraphrase + about 10 playbooks
    sources = set(db.scalars(select(KnowledgeChunk.source)))
    assert all("team" in s.lower() for s in sources)  # every document says it's ours
