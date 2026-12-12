import json
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from agent_helpers import use_fixture_history

from trace_nexus.clients import etherscan
from trace_nexus.clients.etherscan import EtherscanError
from trace_nexus.schemas.enums import EvidenceKind, ListName, RiskBand
from trace_nexus.schemas.shared import AddressRisk, ListHit, RiskFactor
from trace_nexus.services import screening
from trace_nexus.tools import ALL_TOOLS, address_history, list_hits, risk_score, transfer_lookup
from trace_nexus.tools.findings import run_tool
from trace_nexus.tools.risk_score import ScoringUnavailable, risk_finding, score_address

FIXTURES = Path(__file__).parent / "fixtures" / "agents"
A = "0x7a1b2c3d4e5f60718293a4b5c6d7e8f901234567"
S = "0x2b3c4d5e6f708192a3b4c5d6e7f8091a2b3c4d5e"


def records(name: str) -> list[dict]:
    return json.loads((FIXTURES / name).read_text())["result"]


@pytest.fixture(autouse=True)
def chain(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(etherscan, "get_address_txs", lambda address, **_: records("txlist.json"))
    monkeypatch.setattr(
        etherscan, "get_address_token_transfers", lambda address, **_: records("tokentx.json")
    )


def test_the_four_tools_are_langchain_tools() -> None:
    assert [t.name for t in ALL_TOOLS] == [
        "address_history",
        "list_hits",
        "risk_score",
        "transfer_lookup",
    ]
    assert all(t.description for t in ALL_TOOLS)


def test_address_history_summarizes_counts_dust_and_fan_out() -> None:
    [finding] = run_tool(address_history.TOOL, address=A)
    assert finding.kind == EvidenceKind.ADDRESS
    assert finding.source == f"etherscan:address/{A}"
    assert finding.url == f"https://etherscan.io/address/{A}"
    text = finding.summary
    assert "2 ETH transactions and 9 token transfers" in text
    assert "22% of token transfers are zero-value" in text
    assert "250,000 USDT" in text
    assert "6 new addresses within 24 hours" in text


def test_an_address_with_no_history_says_so(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(etherscan, "get_address_txs", lambda address, **_: [])
    monkeypatch.setattr(etherscan, "get_address_token_transfers", lambda address, **_: [])
    [finding] = run_tool(address_history.TOOL, address=A)
    assert "no transactions" in finding.summary


def test_etherscan_failures_become_a_message_not_a_crash(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(address: str, **_: object) -> list[dict]:
        raise EtherscanError("rate limit")

    monkeypatch.setattr(etherscan, "get_address_txs", fail)
    assert run_tool(address_history.TOOL, address=A) == []
    assert "unavailable" in address_history.TOOL.invoke({"address": A})


def test_list_hits_cite_the_list_and_snapshot(monkeypatch: pytest.MonkeyPatch) -> None:
    hit = ListHit(
        address=S, list=ListName.OFAC_SDN, label="Example SDN", list_date=date(2026, 12, 9)
    )
    monkeypatch.setattr(screening, "screen", lambda address: [hit] if address == S else [])
    [finding] = run_tool(list_hits.TOOL, address=S)
    assert finding.kind == EvidenceKind.LIST_HIT
    assert finding.source == "ofac_sdn@2026-12-09"
    assert "OFAC SDN" in finding.summary and "Example SDN" in finding.summary
    assert run_tool(list_hits.TOOL, address=A) == []
    assert "No list hits" in list_hits.TOOL.invoke({"address": A})


def test_without_pr01_there_is_no_score_and_none_is_invented(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(risk_score, "_pr01", None)
    with pytest.raises(ScoringUnavailable):
        score_address(A)
    assert run_tool(risk_score.TOOL, address=A) == []
    assert "No ML risk score" in risk_score.TOOL.invoke({"address": A})


def test_a_pr01_etherscan_failure_means_no_score(monkeypatch: pytest.MonkeyPatch) -> None:
    def fails(address: str) -> AddressRisk:
        raise EtherscanError("replay mode: no cached copy")

    monkeypatch.setattr(risk_score, "_pr01", fails)
    assert run_tool(risk_score.TOOL, address=A) == []
    assert "No ML risk score" in risk_score.TOOL.invoke({"address": A})


def test_risk_finding_reports_score_band_and_factors() -> None:
    risk = AddressRisk(
        address=A,
        score=0.91,
        band=RiskBand.HIGH,
        top_factors=[
            RiskFactor(
                feature="zero_value_token_share",
                value=0.38,
                contribution=0.21,
                description="38% of token transfers are zero-value",
            )
        ],
        list_hits=[],
        model_version="lgbm-2026-12-10",
        scored_at=datetime(2026, 12, 10, 14, 3, 15, tzinfo=UTC),
    )
    finding = risk_finding(risk)
    assert finding.kind == EvidenceKind.MODEL_SCORE
    assert finding.source == "model:lgbm-2026-12-10"
    assert "0.91" in finding.summary and "high" in finding.summary
    assert "38% of token transfers are zero-value" in finding.summary


def test_transfer_lookup_by_counterparty_and_by_hash() -> None:
    [received] = run_tool(transfer_lookup.TOOL, address=A, counterparty=S)
    assert received.kind == EvidenceKind.TRANSACTION
    assert received.summary.startswith(f"250,000 USDT from {S} to {A} on 2026-12-10")
    tx_hash = "0x" + "0b" * 32
    [by_hash] = run_tool(transfer_lookup.TOOL, address=A, tx_hash=tx_hash)
    assert by_hash.source == f"etherscan:tx/{tx_hash}"
    assert by_hash.url == f"https://etherscan.io/tx/{tx_hash}"
    assert "No matching transfers" in transfer_lookup.TOOL.invoke(
        {"address": A, "counterparty": "0x" + "99" * 20}
    )


def test_tool_arguments_are_validated() -> None:
    with pytest.raises(ValueError):
        run_tool(address_history.TOOL, address="not-an-address")


def test_history_fakes_accept_pr01s_max_age(monkeypatch: pytest.MonkeyPatch) -> None:
    # PR-01's score_address calls the client with max_age=...; the fakes must take it too.
    assert etherscan.get_address_txs(A, max_age=3600) == records("txlist.json")
    assert etherscan.get_address_token_transfers(A, max_age=3600) == records("tokentx.json")
    use_fixture_history(monkeypatch)
    assert etherscan.get_address_txs(A, max_age=3600) == records("txlist.json")
    assert etherscan.get_address_token_transfers(A, max_age=3600) == records("tokentx.json")
