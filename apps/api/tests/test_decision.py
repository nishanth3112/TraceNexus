import pytest
from agent_helpers import Events, FakeComplete, load_alert

from trace_nexus.agents import decision
from trace_nexus.agents.evidence import EvidenceBook
from trace_nexus.agents.schemas import Analyses, DecisionResult, TriageResult
from trace_nexus.schemas.enums import AlertReason, Recommendation, RiskBand, Task
from trace_nexus.schemas.shared import Claim
from trace_nexus.tools.findings import Finding


def book_with_two() -> EvidenceBook:
    book = EvidenceBook()
    book.add(
        [
            Finding(kind="transaction", summary="250,000 USDT", source="etherscan:tx/0x01"),
            Finding(kind="list_hit", summary="On the SDN list", source="ofac_sdn@2026-12-09"),
        ]
    )
    return book


TRIAGE = TriageResult(
    risk_band=RiskBand.HIGH,
    summary="Listed address received 250,000 USDT.",
    claims=[Claim(text="Listed.", evidence_ids=["E2"])],
)


def decide(claims: list[Claim], recommendation: str = "escalate") -> FakeComplete:
    return FakeComplete(
        lambda schema, messages: DecisionResult(
            recommendation=recommendation, risk_band="high", summary="Escalate.", claims=claims
        )
    )


def test_decision_builds_the_report_from_all_evidence(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = decide(
        [Claim(text="Listed.", evidence_ids=["E2"]), Claim(text="Sent.", evidence_ids=["E1", "E9"])]
    )
    monkeypatch.setattr(decision, "complete", fake)
    events = Events()

    report = decision.run_decision(
        load_alert(), Analyses(triage=TRIAGE), book_with_two(), events.append
    )

    assert report.recommendation == Recommendation.ESCALATE
    assert [c.evidence_ids for c in report.claims] == [["E2"], ["E1"]]
    assert [e.id for e in report.evidence] == ["E1", "E2"]
    [call] = fake.calls
    assert call["task"] == Task.DECISION
    prompt = call["messages"][1]["content"]
    assert "Listed address received 250,000 USDT." in prompt
    assert "behavioral: unavailable" in prompt  # missing analyses are named, not hidden
    assert events[-1].data == {
        "status": "ok", "claims_dropped": 0, "ids_dropped": 1, "list_hit_escalated": False
    }  # fmt: skip


def test_the_prompt_says_a_list_hit_is_never_monitored_or_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = decide([Claim(text="Listed.", evidence_ids=["E2"])])
    monkeypatch.setattr(decision, "complete", fake)
    decision.run_decision(load_alert(), Analyses(), book_with_two(), Events().append)
    system = fake.calls[0]["messages"][0]["content"]
    assert "sanctioned_counterparty or scam_counterparty" in system
    assert "never monitor or close" in system


@pytest.mark.parametrize(
    "reason", [AlertReason.SANCTIONED_COUNTERPARTY, AlertReason.SCAM_COUNTERPARTY]
)
@pytest.mark.parametrize("given", ["monitor", "close"])
def test_a_list_hit_alert_is_raised_to_escalate(
    monkeypatch: pytest.MonkeyPatch, reason: AlertReason, given: str
) -> None:
    claims = [Claim(text="Listed.", evidence_ids=["E2"])]
    monkeypatch.setattr(decision, "complete", decide(claims, recommendation=given))
    events = Events()
    alert = load_alert(reasons=[reason, AlertReason.ML_HIGH_RISK])

    report = decision.run_decision(alert, Analyses(), book_with_two(), events.append)

    assert report.recommendation == Recommendation.ESCALATE
    assert report.summary.startswith(f"Raised from {given} to escalate: the alert reason {reason}")
    assert report.summary.endswith("Escalate.")  # the model's own summary is kept
    assert report.claims == claims
    assert events[-1].data["list_hit_escalated"] is True


def test_without_a_list_hit_the_recommendation_stands(monkeypatch: pytest.MonkeyPatch) -> None:
    claims = [Claim(text="Listed.", evidence_ids=["E2"])]
    monkeypatch.setattr(decision, "complete", decide(claims, recommendation="monitor"))
    events = Events()
    alert = load_alert(reasons=[AlertReason.ML_HIGH_RISK])
    report = decision.run_decision(alert, Analyses(), book_with_two(), events.append)
    assert (report.recommendation, report.summary) == (Recommendation.MONITOR, "Escalate.")
    assert events[-1].data["list_hit_escalated"] is False


def test_no_surviving_claim_means_insufficient_evidence(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(decision, "complete", decide([Claim(text="Made up.", evidence_ids=["E7"])]))
    events = Events()
    report = decision.run_decision(load_alert(), Analyses(), book_with_two(), events.append)
    assert report.recommendation == Recommendation.INSUFFICIENT_EVIDENCE
    assert report.claims == []
    assert report.summary.startswith("No claim cited evidence that exists")
    assert events[-1].data["claims_dropped"] == 1


def test_a_failed_decision_call_reports_insufficient_evidence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(decision, "complete", FakeComplete(None))
    events = Events()
    report = decision.run_decision(
        load_alert(), Analyses(triage=TRIAGE), book_with_two(), events.append
    )
    assert report.recommendation == Recommendation.INSUFFICIENT_EVIDENCE
    assert report.risk_band == RiskBand.HIGH  # the triage band, since nothing better exists
    assert len(report.evidence) == 2  # the evidence still goes to the analyst
    assert "timeout" in report.summary
    assert events[-1].data == {"status": "unavailable", "error_code": "timeout"}


def test_without_any_band_a_failed_decision_says_medium(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(decision, "complete", FakeComplete(None))
    report = decision.run_decision(
        load_alert(address_risk=None), Analyses(), EvidenceBook(), Events().append
    )
    assert report.risk_band == RiskBand.MEDIUM


def test_an_escalated_list_hit_keeps_its_band_without_calling_the_case_low_risk(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    said = "One weak signal."
    fake = FakeComplete(
        lambda schema, messages: DecisionResult(
            recommendation="monitor",
            risk_band="low",
            summary=said,
            claims=[Claim(text="Listed.", evidence_ids=["E2"])],
        )
    )
    monkeypatch.setattr(decision, "complete", fake)
    alert = load_alert(reasons=[AlertReason.SCAM_COUNTERPARTY])
    report = decision.run_decision(alert, Analyses(), book_with_two(), Events().append)
    assert (report.recommendation, report.risk_band) == (Recommendation.ESCALATE, RiskBand.LOW)
    added = report.summary.removesuffix(said)
    assert "low" not in added.lower()
