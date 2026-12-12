import contextlib
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from test_alerts_api import ADDRESS_RISK, add_alert

from trace_nexus.db.models import Alert, Investigation
from trace_nexus.schemas.enums import Role
from trace_nexus.schemas.shared import (
    AgentEvent,
    AlertContext,
    ChatAnswer,
    ChatMessage,
    Evidence,
    InvestigationReport,
)
from trace_nexus.services import auth, investigations

REPORT = {
    "recommendation": "escalate", "risk_band": "high", "summary": "Sent to an SDN address.",
    "claims": [{"text": "The counterparty is on the OFAC SDN list.", "evidence_ids": ["E1"]}],
    "evidence": [{"id": "E1", "kind": "list_hit", "summary": "Listed on OFAC SDN",
                  "source": "ofac_sdn@2026-12-12", "url": None}],
}  # fmt: skip


@pytest.fixture(autouse=True)
def same_session(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    """Background runs use the test's rolled-back session."""
    monkeypatch.setattr(investigations, "_session", lambda: contextlib.nullcontext(db))


@pytest.fixture
def agents(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Fake PR-05: the workflow emits two events and returns REPORT; chat echoes the question."""
    seen: dict[str, Any] = {"alerts": [], "chats": []}

    def run(alert: AlertContext, emit: Callable[[AgentEvent], None]) -> InvestigationReport:
        seen["alerts"].append(alert)
        emit(AgentEvent(type="agent_started", agent="risk_triage", message="Triaging alert"))
        emit(AgentEvent(type="agent_finished", agent="risk_triage", message="Triage done"))
        return InvestigationReport.model_validate(REPORT)

    def chat(
        question: str, report: InvestigationReport, evidence: list[Evidence], history: list
    ) -> ChatAnswer:
        seen["chats"].append((question, [m.content for m in history]))
        return ChatAnswer(answer=f"About: {question}", evidence_ids=["E1", "E99"])

    monkeypatch.setattr(investigations, "run_investigation", run)
    monkeypatch.setattr(investigations, "answer_chat", chat)
    return seen


@pytest.fixture
def alert(db: Session) -> Alert:
    return add_alert(db, 1, ["sanctioned_counterparty"], address_risk=ADDRESS_RISK)


def viewer() -> dict[str, str]:
    return {"Authorization": f"Bearer {auth.issue_token('viewer', Role.VIEWER)[0]}"}


def start(client: TestClient, alert: Alert) -> dict[str, Any]:
    response = client.post("/api/investigations", json={"alert_id": str(alert.id)})
    assert response.status_code == 202, response.text
    return response.json()


def test_a_run_ends_awaiting_review_with_its_report_and_events(
    client: TestClient, alert: Alert, agents: dict[str, Any]
) -> None:
    created = start(client, alert)
    assert set(created) == {"id", "alert_id", "status", "created_at"}
    assert created["status"] == "queued"
    [context] = agents["alerts"]
    assert str(context.investigation_id) == created["id"] and context.address == alert.address

    body = client.get(f"/api/investigations/{created['id']}").json()
    assert body["status"] == "awaiting_review" and body["created_by"] == "analyst"
    assert body["report"] == REPORT
    assert (body["error"], body["chat"], body["decision"]) == (None, [], None)

    events = client.get(f"/api/investigations/{created['id']}/events").json()
    assert events["status"] == "awaiting_review"
    assert [(e["seq"], e["type"]) for e in events["items"]] == [
        (1, "status_changed"), (2, "agent_started"), (3, "agent_finished"), (4, "status_changed"),
    ]  # fmt: skip
    assert events["items"][-1]["data"] == {"status": "awaiting_review"}
    later = client.get(f"/api/investigations/{created['id']}/events?after=2").json()
    assert [e["seq"] for e in later["items"]] == [3, 4]


def test_an_alert_gets_one_live_investigation(
    client: TestClient, alert: Alert, agents: dict[str, Any]
) -> None:
    start(client, alert)
    again = client.post("/api/investigations", json={"alert_id": str(alert.id)})
    assert again.status_code == 409 and again.json()["error"]["code"] == "invalid_state"
    unknown = client.post("/api/investigations", json={"alert_id": str(uuid4())})
    assert unknown.status_code == 404


def test_a_failed_run_records_why_and_can_be_rerun(
    client: TestClient, alert: Alert, agents: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(alert: AlertContext, emit: Callable) -> InvestigationReport:
        raise RuntimeError("model said no")

    working = investigations.run_investigation  # the agents fixture's fake
    monkeypatch.setattr(investigations, "run_investigation", broken)
    created = start(client, alert)
    body = client.get(f"/api/investigations/{created['id']}").json()
    assert body["status"] == "failed" and body["report"] is None
    assert body["error"]["code"] == "agent_error"
    assert "model said no" not in body["error"]["message"]  # internals stay in the server log
    audit = client.get(f"/api/investigations/{created['id']}/audit").json()["items"]
    assert [(a["action"], a["actor"], a["role"]) for a in audit] == [
        ("investigation_created", "analyst", "analyst"), ("investigation_failed", "system", None),
    ]  # fmt: skip
    monkeypatch.setattr(investigations, "run_investigation", working)
    assert client.post("/api/investigations", json={"alert_id": str(alert.id)}).status_code == 202


def test_a_viewer_reads_but_cannot_post(
    client: TestClient, alert: Alert, agents: dict[str, Any]
) -> None:
    created = start(client, alert)
    url = f"/api/investigations/{created['id']}"
    assert client.get(url, headers=viewer()).status_code == 200
    for path, body in [
        ("/api/investigations", {"alert_id": str(alert.id)}),
        (f"{url}/chat", {"message": "hi"}),
        (f"{url}/decision", {"decision": "approve"}),
    ]:
        response = client.post(path, json=body, headers=viewer())
        assert response.status_code == 403 and response.json()["error"]["code"] == "forbidden"


def test_chat_answers_from_the_report_and_keeps_the_history(
    client: TestClient, alert: Alert, agents: dict[str, Any]
) -> None:
    url = f"/api/investigations/{start(client, alert)['id']}"
    first = client.post(f"{url}/chat", json={"message": "Why escalate?"})
    assert first.status_code == 200
    assert first.json() == {"answer": "About: Why escalate?", "evidence_ids": ["E1"]}  # E99 dropped
    client.post(f"{url}/chat", json={"message": "Anything else?"})
    assert agents["chats"][1] == ("Anything else?", ["Why escalate?", "About: Why escalate?"])
    chat = client.get(url).json()["chat"]
    assert [ChatMessage.model_validate(m).role for m in chat] == [
        "analyst", "assistant", "analyst", "assistant",
    ]  # fmt: skip
    assert chat[1]["evidence_ids"] == ["E1"]
    actions = [a["action"] for a in client.get(f"{url}/audit").json()["items"]]
    assert actions.count("chat_message") == 2


def test_chat_waits_for_a_report(client: TestClient, db: Session, alert: Alert) -> None:
    investigation = Investigation(alert_id=alert.id, status="running", created_by="analyst")
    db.add(investigation)
    db.flush()
    response = client.post(f"/api/investigations/{investigation.id}/chat", json={"message": "?"})
    assert response.status_code == 409


def test_decision_is_recorded_once(
    client: TestClient, alert: Alert, agents: dict[str, Any]
) -> None:
    url = f"/api/investigations/{start(client, alert)['id']}"
    note = "Confirmed SDN match."
    response = client.post(f"{url}/decision", json={"decision": "approve", "note": note})
    assert response.status_code == 200
    result = response.json()
    assert set(result) == {
        "investigation_id", "status", "decision", "note", "decided_by", "decided_at",
    }  # fmt: skip
    assert (result["status"], result["decision"], result["decided_by"]) == (
        "approved", "approve", "analyst",
    )  # fmt: skip
    body = client.get(url).json()
    assert body["status"] == "approved" and body["decision"]["note"] == note
    assert client.post(f"{url}/decision", json={"decision": "reject"}).status_code == 409
    audit = client.get(f"{url}/audit").json()["items"]
    assert audit[-1]["action"] == "decision_recorded"
    assert audit[-1]["detail"] == f"approve: {note}"
    events = client.get(f"{url}/events").json()
    assert events["items"][-1]["data"] == {"status": "approved"}


def test_a_long_note_is_rejected(client: TestClient, alert: Alert, agents: dict[str, Any]) -> None:
    url = f"/api/investigations/{start(client, alert)['id']}"
    response = client.post(f"{url}/decision", json={"decision": "reject", "note": "x" * 2001})
    assert response.status_code == 422


def test_audit_pages_oldest_first(client: TestClient, alert: Alert, agents: dict[str, Any]) -> None:
    url = f"/api/investigations/{start(client, alert)['id']}"
    client.post(f"{url}/chat", json={"message": "one"})
    client.post(f"{url}/decision", json={"decision": "reject"})
    first = client.get(f"{url}/audit?limit=2").json()
    rest = client.get(f"{url}/audit?limit=2&cursor={first['next_cursor']}").json()
    actions = [a["action"] for a in first["items"] + rest["items"]]
    assert actions == ["investigation_created", "chat_message", "decision_recorded"]
    assert rest["next_cursor"] is None


def test_unknown_investigation_is_404(client: TestClient) -> None:
    missing = uuid4()
    for path in ("", "/events", "/audit"):
        assert client.get(f"/api/investigations/{missing}{path}").status_code == 404


def test_runs_cut_off_by_a_restart_are_marked_interrupted(db: Session, alert: Alert) -> None:
    stuck = Investigation(alert_id=alert.id, status="running", created_by="analyst")
    db.add(stuck)
    db.flush()
    assert investigations.mark_interrupted() == 1
    db.refresh(stuck)
    assert (stuck.status, stuck.error_code) == ("failed", "interrupted")


def test_alerts_and_dashboard_follow_the_latest_investigation(
    client: TestClient, db: Session, alert: Alert, agents: dict[str, Any]
) -> None:
    other = add_alert(db, 2, ["scam_counterparty"])
    earlier = datetime(
        2026, 1, 1, tzinfo=UTC
    )  # one test transaction gives every row the same now()
    db.add(
        Investigation(alert_id=alert.id, status="failed", created_by="analyst", created_at=earlier)
    )
    db.flush()
    created = start(client, alert)  # the re-run after the failure is the latest
    item = client.get(f"/api/alerts/{alert.id}").json()
    assert (item["investigation_id"], item["investigation_status"]) == (
        created["id"], "awaiting_review",
    )  # fmt: skip
    client.post(f"/api/investigations/{created['id']}/decision", json={"decision": "approve"})

    def listed(query: str) -> list[str]:
        return [a["id"] for a in client.get(f"/api/alerts?{query}").json()["items"]]

    assert listed("open=true") == [str(other.id)]  # decided alerts are closed
    assert listed("open=false") == [str(alert.id)]
    assert client.get("/api/alerts").json()["items"][1]["investigation_status"] == "approved"
    summary = client.get("/api/dashboard/summary").json()
    assert summary["alerts_open"] == 1
    assert summary["investigations_by_status"] == {
        "queued": 0, "running": 0, "awaiting_review": 0, "approved": 1, "rejected": 0,
        "failed": 1,
    }  # fmt: skip


def test_the_real_workflow_runs_end_to_end_in_mock_mode(client: TestClient, alert: Alert) -> None:
    created = start(client, alert)  # no agents fixture: PR-05's workflow with LLM_MODE=mock
    body = client.get(f"/api/investigations/{created['id']}").json()
    assert body["status"] == "awaiting_review", body["error"]
    evidence = {e["id"] for e in body["report"]["evidence"]}
    assert all(set(c["evidence_ids"]) <= evidence for c in body["report"]["claims"])
    events = client.get(f"/api/investigations/{created['id']}/events").json()["items"]
    assert [e["seq"] for e in events] == list(range(1, len(events) + 1))
    assert {"agent_started", "agent_finished", "model_call"} <= {e["type"] for e in events}
