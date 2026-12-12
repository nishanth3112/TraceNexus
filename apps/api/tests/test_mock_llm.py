import json
from datetime import datetime
from uuid import UUID

import pytest
from pydantic import BaseModel, Field

from trace_nexus.llm import mock
from trace_nexus.llm.mock import mock_call, register_mock
from trace_nexus.schemas.enums import Recommendation, RiskBand, Task
from trace_nexus.schemas.shared import Claim, Evidence, InvestigationReport

MESSAGES = [{"role": "user", "content": "x" * 400}]


class Everything(BaseModel):
    count: int = Field(ge=3)
    ratio: float = Field(gt=0.5)
    note: str | None
    flag: bool
    tags: list[str]
    claim: Claim
    run_id: UUID
    at: datetime
    extra: dict[str, int]
    level: int = 7


def build(schema: type[BaseModel], task: Task = Task.TRIAGE) -> BaseModel:
    return schema.model_validate_json(mock_call(task, schema, MESSAGES).text)


def test_report_gets_first_enum_values_and_empty_lists() -> None:
    report = build(InvestigationReport)
    assert report == InvestigationReport(
        recommendation=Recommendation.ESCALATE,
        risk_band=RiskBand.LOW,
        summary="mock",
        claims=[],
        evidence=[],
    )


def test_generic_builder_covers_each_field_kind() -> None:
    value = build(Everything)
    assert isinstance(value, Everything)
    assert (value.count, value.note, value.flag, value.tags, value.extra) == (
        3,
        None,
        False,
        [],
        {},
    )
    assert value.ratio > 0.5
    assert value.claim.evidence_ids == ["mock"]  # min_length=1 gets one item
    assert value.level == 7  # defaults are kept


def test_output_is_deterministic_per_task_and_schema() -> None:
    first, again = build(Everything), build(Everything)
    other = build(Everything, Task.DECISION)
    assert first == again
    assert first.run_id != other.run_id


def test_tokens_are_estimated_from_text_length() -> None:
    result = mock_call(Task.TRIAGE, InvestigationReport, MESSAGES)
    assert result.input_tokens == 100
    assert result.output_tokens == len(result.text) // 4


def test_registered_factory_wins(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mock, "_factories", {})
    seen: list[list[dict[str, str]]] = []

    def factory(messages: list[dict[str, str]]) -> Claim:
        seen.append(messages)
        return Claim(text="registered", evidence_ids=["E1"])

    register_mock(Claim, factory)
    assert json.loads(mock_call(Task.POLICY, Claim, MESSAGES).text)["text"] == "registered"
    assert seen == [MESSAGES]


def test_schema_the_builder_cannot_satisfy_asks_for_a_factory() -> None:
    with pytest.raises(ValueError, match="register_mock"):
        mock_call(Task.POLICY, Evidence, MESSAGES)  # id must match ^E\d+$
