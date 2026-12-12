import json

import pytest
from agent_helpers import Events, FakeComplete, load_alert, use_fixture_history

from trace_nexus.agents import behavioral, crew_llm
from trace_nexus.agents.crew_llm import MAX_CALLS, GatewayLLM
from trace_nexus.agents.evidence import EvidenceBook
from trace_nexus.agents.schemas import AgentText
from trace_nexus.schemas.enums import Task
from trace_nexus.schemas.shared import CallContext

A = "0x7a1b2c3d4e5f60718293a4b5c6d7e8f901234567"
S = "0x2b3c4d5e6f708192a3b4c5d6e7f8091a2b3c4d5e"


@pytest.fixture(autouse=True)
def history(monkeypatch: pytest.MonkeyPatch) -> None:
    use_fixture_history(monkeypatch)


def scripted(*texts: str) -> FakeComplete:
    replies = list(texts)
    return FakeComplete(lambda schema, messages: AgentText(text=replies.pop(0)))


def llm() -> GatewayLLM:
    return GatewayLLM(ctx=CallContext(investigation_id=None, risk_band=None))


def test_wrapper_sends_text_schema_calls_through_the_gateway(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = scripted("Thought: look\nAction: x\nAction Input: {}\nObservation: invented")
    monkeypatch.setattr(crew_llm, "complete", fake)
    wrapper = llm()

    text = wrapper.call(
        [{"role": "system", "content": "Tools..."}, {"role": "tool", "content": "obs"}]
    )

    assert text == "Thought: look\nAction: x\nAction Input: {}"  # cut at the stop word
    [call] = fake.calls
    assert (call["task"], call["schema"]) == (Task.BEHAVIORAL, AgentText)
    assert [m["role"] for m in call["messages"]] == ["system", "system", "user"]
    assert '"text"' in call["messages"][0]["content"]
    assert wrapper.supports_function_calling() is False
    assert wrapper.supports_stop_words() is False


def test_wrapper_accepts_a_plain_string(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = scripted("Final Answer: hi")
    monkeypatch.setattr(crew_llm, "complete", fake)
    llm().call("Hello")
    assert fake.calls[0]["messages"][-1] == {"role": "user", "content": "Hello"}


def test_a_gateway_failure_ends_the_crew_without_raising(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(crew_llm, "complete", FakeComplete(None))
    wrapper = llm()
    assert "Final Answer:" in wrapper.call("go")
    assert wrapper.error_code == "timeout"
    assert "Final Answer:" in wrapper.call("again")  # no further gateway calls
    assert wrapper.calls == 1


def test_the_wrapper_stops_calling_after_the_cap(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = scripted(*["Thought: more\nAction: x\nAction Input: {}"] * 10)
    monkeypatch.setattr(crew_llm, "complete", fake)
    wrapper = llm()
    for _ in range(MAX_CALLS + 2):
        wrapper.call("go")
    assert len(fake.calls) == MAX_CALLS == 4
    assert wrapper.error_code == "call_cap"


def final(evidence_id: str) -> str:
    answer = {
        "summary": "Funds fanned out to 6 new addresses within a day.",
        "claims": [
            {"text": "Received 250,000 USDT from the sender.", "evidence_ids": [evidence_id]}
        ],
    }
    return f"Thought: I have enough.\nFinal Answer: {json.dumps(answer)}"


def test_the_crew_uses_a_tool_then_answers_with_cited_claims(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    lookup = json.dumps({"address": A, "counterparty": S})
    fake = scripted(
        f"Thought: check the sender.\nAction: transfer_lookup\nAction Input: {lookup}",
        final("E2"),
    )
    monkeypatch.setattr(crew_llm, "complete", fake)
    book, events = EvidenceBook(), Events()  # empty: the crew's tool finding becomes E1

    result = behavioral.run_behavioral(load_alert(), book, events.append)

    assert len(fake.calls) == 2
    assert [e.kind.value for e in book.items] == ["transaction"]
    assert ("tool_call", "behavioral") in events.types()
    assert result is not None
    assert result.claims == []  # E2 doesn't exist, so the citation check drops the claim


def test_the_crew_cites_what_its_tool_found(monkeypatch: pytest.MonkeyPatch) -> None:
    lookup = json.dumps({"address": A, "counterparty": S})
    fake = scripted(
        f"Thought: check the sender.\nAction: transfer_lookup\nAction Input: {lookup}",
        final("E1"),
    )
    monkeypatch.setattr(crew_llm, "complete", fake)
    book = EvidenceBook()
    result = behavioral.run_behavioral(load_alert(), book, Events().append)
    second_call = "\n".join(m["content"] for m in fake.calls[1]["messages"])
    assert "[E1] (transaction) 250,000 USDT" in second_call  # the crew saw the ID
    assert result is not None and result.claims[0].evidence_ids == ["E1"]
    assert "6 new addresses" in result.summary


def test_a_crew_that_never_answers_uses_at_most_four_calls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    lookup = json.dumps({"address": A, "counterparty": S})
    fake = scripted(*[f"Thought: again\nAction: transfer_lookup\nAction Input: {lookup}"] * 10)
    monkeypatch.setattr(crew_llm, "complete", fake)
    events = Events()
    assert behavioral.run_behavioral(load_alert(), EvidenceBook(), events.append) is None
    assert len(fake.calls) <= 4
    assert events[-1].data["status"] == "unavailable"


def test_the_behavioral_agent_reports_unavailable_on_gateway_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(crew_llm, "complete", FakeComplete(None))
    events = Events()
    assert behavioral.run_behavioral(load_alert(), EvidenceBook(), events.append) is None
    assert events[-1].data == {"status": "unavailable", "error_code": "timeout"}
