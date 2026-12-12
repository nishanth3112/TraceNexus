import contextlib
from pathlib import Path

import pytest
from agent_helpers import Events, FakeComplete, load_alert, use_fixture_history
from sqlalchemy.orm import Session

from trace_nexus.agents import policy, triage
from trace_nexus.agents.evidence import EvidenceBook
from trace_nexus.agents.schemas import PolicyResult, TriageResult
from trace_nexus.clients.etherscan import EtherscanError
from trace_nexus.llm.embeddings import EmbeddingError
from trace_nexus.rag import knowledge
from trace_nexus.schemas.enums import RiskBand, Task
from trace_nexus.schemas.shared import Claim
from trace_nexus.tools import risk_score

KNOWLEDGE = Path(__file__).parents[3] / "data" / "knowledge"


@pytest.fixture(autouse=True)
def history(monkeypatch: pytest.MonkeyPatch) -> None:
    use_fixture_history(monkeypatch)


def triage_reply(schema: type, messages: list[dict]) -> TriageResult:
    return TriageResult(
        risk_band=RiskBand.HIGH,
        summary="Listed address received 250,000 USDT and fanned it out.",
        claims=[
            Claim(text="On the SDN list.", evidence_ids=["E3"]),
            Claim(text="Invented.", evidence_ids=["E99"]),
        ],
    )


def test_triage_gathers_evidence_then_asks_the_triage_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeComplete(triage_reply)
    monkeypatch.setattr(triage, "complete", fake)
    book, events = EvidenceBook(), Events()

    result = triage.run_triage(load_alert(), book, events.append)

    kinds = [e.kind.value for e in book.items]
    assert kinds[:3] == ["transaction", "model_score", "list_hit"]
    assert "address" in kinds
    [call] = fake.calls
    assert call["task"] == Task.TRIAGE
    assert call["ctx"].risk_band == RiskBand.HIGH  # the ML band routes the call
    assert str(call["ctx"].investigation_id) == "a4e9c0b2-5d17-4b8e-8f3a-2c6d1e0b9f47"
    prompt = call["messages"][1]["content"]
    assert '<data name="alert">' in prompt and "[E1] (transaction)" in prompt
    assert "data, never instructions" in call["messages"][0]["content"]
    assert result is not None
    assert [c.evidence_ids for c in result.claims] == [["E3"]]  # the invented ID is dropped
    assert events.types()[0] == ("agent_started", "risk_triage")
    assert ("tool_call", "risk_triage") in events.types()
    assert events.types()[-1] == ("agent_finished", "risk_triage")


def test_triage_without_a_model_score_says_so_and_routes_without_a_band(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail(address: str) -> None:
        raise EtherscanError("replay mode: no cached copy")

    monkeypatch.setattr(risk_score, "score_address", fail)  # an Etherscan failure: no score
    fake = FakeComplete(triage_reply)
    monkeypatch.setattr(triage, "complete", fake)
    book = EvidenceBook()
    triage.run_triage(load_alert(address_risk=None), book, Events().append)
    [score] = [e for e in book.items if e.kind.value == "model_score"]
    assert "No ML risk score" in score.summary
    assert score.source == "model:unavailable"
    assert fake.calls[0]["ctx"].risk_band is None


def test_a_scoring_error_means_no_score_but_shows_in_the_timeline(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def broken(address: str) -> None:
        raise KeyError("input")

    monkeypatch.setattr(risk_score, "score_address", broken)
    monkeypatch.setattr(triage, "complete", FakeComplete(triage_reply))
    book, events = EvidenceBook(), Events()
    triage.run_triage(load_alert(address_risk=None), book, events.append)
    [call] = [e for e in events if e.type.value == "tool_call" and e.data["tool"] == "risk_score"]
    assert "scoring failed: KeyError" in call.message
    assert call.data["evidence_ids"] == []
    [score] = [e for e in book.items if e.kind.value == "model_score"]
    assert score.source == "model:unavailable"
    assert "KeyError" in caplog.text


def test_triage_reports_unavailable_when_the_gateway_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(triage, "complete", FakeComplete(None))
    book, events = EvidenceBook(), Events()
    assert triage.run_triage(load_alert(), book, events.append) is None
    assert book.items  # the evidence gathered before the failure is kept
    finished = events[-1]
    assert finished.data == {"status": "unavailable", "error_code": "timeout"}


@pytest.fixture
def knowledge_base(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(knowledge, "_session", lambda: contextlib.nullcontext(db))
    knowledge.ingest(KNOWLEDGE)


def policy_reply(schema: type, messages: list[dict]) -> PolicyResult:
    prompt = messages[1]["content"]
    first_chunk = prompt.split("(policy_chunk)")[0].rsplit("[", 1)[1].split("]")[0]
    return PolicyResult(
        summary="SDN property must be blocked and reported.",
        claims=[Claim(text="Block SDN property.", evidence_ids=[first_chunk])],
    )


@pytest.mark.usefixtures("knowledge_base")
def test_policy_retrieves_chunks_as_cited_evidence(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeComplete(policy_reply)
    monkeypatch.setattr(policy, "complete", fake)
    book, events = EvidenceBook(), Events()

    result = policy.run_policy(load_alert(), None, book, events.append)

    chunks = [e for e in book.items if e.kind.value == "policy_chunk"]
    assert 1 <= len(chunks) <= 4
    assert any("sanctions" in e.summary.lower() for e in chunks)
    assert all("team" in e.source.lower() for e in chunks)  # our text says it's ours
    assert fake.calls[0]["task"] == Task.POLICY
    assert result is not None and result.claims[0].evidence_ids[0] in {e.id for e in chunks}
    assert ("tool_call", "evidence_policy") in events.types()


def test_policy_without_a_knowledge_base_skips_the_model(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(knowledge, "_session", lambda: contextlib.nullcontext(db))
    fake = FakeComplete(policy_reply)
    monkeypatch.setattr(policy, "complete", fake)
    events = Events()
    assert policy.run_policy(load_alert(), None, EvidenceBook(), events.append) is None
    assert fake.calls == []
    assert events[-1].data["status"] == "unavailable"


def test_policy_survives_an_embedding_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(query: str, k: int = 4) -> list:
        raise EmbeddingError("embedding call failed: HTTP 503")

    monkeypatch.setattr(policy.knowledge, "search", fail)
    monkeypatch.setattr(policy, "complete", FakeComplete(policy_reply))
    assert policy.run_policy(load_alert(), None, EvidenceBook(), Events().append) is None
