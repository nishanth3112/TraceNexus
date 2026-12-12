"""Shared setup for agent tests: the fixture alert, Etherscan history and a fake complete()."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel

from trace_nexus.clients import etherscan
from trace_nexus.llm.gateway import GatewayError
from trace_nexus.schemas.shared import AgentEvent, AlertContext

FIXTURES = Path(__file__).parent / "fixtures" / "agents"


def load_alert(**overrides: Any) -> AlertContext:
    alert = AlertContext.model_validate_json((FIXTURES / "alert_sdn.json").read_text())
    return alert.model_copy(update=overrides)


def records(name: str) -> list[dict]:
    return json.loads((FIXTURES / name).read_text())["result"]


def use_fixture_history(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(etherscan, "get_address_txs", lambda address, **_: records("txlist.json"))
    monkeypatch.setattr(
        etherscan, "get_address_token_transfers", lambda address, **_: records("tokentx.json")
    )


class FakeComplete:
    """Stands in for gateway.complete: records each call and returns `reply(schema, messages)`."""

    def __init__(self, reply: Callable[[type[BaseModel], list[dict]], BaseModel] | None = None):
        self.calls: list[dict[str, Any]] = []
        self.reply = reply

    def __call__(self, task: Any, messages: list[dict], schema: type[BaseModel], ctx: Any) -> Any:
        self.calls.append({"task": task, "messages": messages, "schema": schema, "ctx": ctx})
        if self.reply is None:
            raise GatewayError("timeout", "every model failed")
        return self.reply(schema, messages)


class Events(list[AgentEvent]):
    def types(self) -> list[tuple[str, str | None]]:
        return [(e.type.value, e.agent.value if e.agent else None) for e in self]
