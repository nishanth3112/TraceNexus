import builtins
from typing import Any

import pytest

from trace_nexus.services import screening

LABELS = "trace_nexus.services.labels"
real_import = builtins.__import__


def failing_import(missing: str) -> Any:
    def fake(name: str, *args: Any, **kwargs: Any) -> Any:
        if name == LABELS:
            raise ModuleNotFoundError(f"No module named '{missing}'", name=missing)
        return real_import(name, *args, **kwargs)

    return fake


def test_a_missing_labels_module_turns_screening_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(builtins, "__import__", failing_import(LABELS))
    assert screening._load_labels_screen() is None


def test_a_broken_labels_module_is_not_swallowed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(builtins, "__import__", failing_import("lightgbm"))
    with pytest.raises(ModuleNotFoundError, match="lightgbm"):
        screening._load_labels_screen()
