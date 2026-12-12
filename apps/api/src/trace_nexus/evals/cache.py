"""Prompt cache around `llm.gateway.complete`, so reruns replay saved responses at no cost."""

import hashlib
import json
from collections.abc import Callable
from pathlib import Path
from time import perf_counter
from typing import Any


class PromptCache:
    """Wraps the gateway once per process; the runner sets `setup` and reads the counters."""

    def __init__(self, directory: Path, mode: str, enabled: bool) -> None:
        self.directory = directory
        self.mode = mode
        self.enabled = enabled
        self.setup = ""
        self.reset()

    def reset(self) -> None:
        self.hits = 0
        self.misses = 0
        self.llm_ms = 0.0  # recorded model latency, cached or live
        self.wall_ms = 0.0  # time actually spent inside the wrapper
        self.outputs: list[tuple[str, Any]] = []  # (task, result) per call, before any checks

    def key(self, task: Any, messages: list[dict[str, str]], schema: type) -> str:
        raw = json.dumps([self.mode, self.setup, str(task), messages, schema.__name__])
        return hashlib.sha256(raw.encode()).hexdigest()

    def wrap(self, complete: Callable[..., Any]) -> Callable[..., Any]:
        def cached(task: Any, messages: list[dict[str, str]], schema: type, ctx: Any) -> Any:
            start = perf_counter()
            path = self.directory / f"{self.key(task, messages, schema)}.json"
            if self.enabled and path.exists():
                entry = json.loads(path.read_text())
                result = schema.model_validate(entry["output"])
                self.hits += 1
                self.llm_ms += entry["latency_ms"]
            else:
                result = complete(task, messages, schema, ctx)
                ms = (perf_counter() - start) * 1000
                self.misses += 1
                self.llm_ms += ms
                if self.enabled:
                    self._save(path, task, schema, ms, result)
            self.wall_ms += (perf_counter() - start) * 1000
            self.outputs.append((str(task), result))
            return result

        return cached

    def scenario_cost(self, scenario_id: str, measured: float) -> float:
        """Costs come from live calls only (a replayed call writes no agent_executions row). Save a
        fully live run's cost and reuse it whenever any call was replayed."""
        if not self.enabled:
            return measured
        path = self.directory / "costs.json"
        costs = json.loads(path.read_text()) if path.exists() else {}
        key = f"{self.setup}/{scenario_id}"
        if self.hits:
            if key not in costs:
                print(f"warning: {key} was partly replayed with no saved cost; cost is understated")
            return costs.get(key, measured)
        costs[key] = measured
        self.directory.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(costs, indent=2, sort_keys=True) + "\n")
        return measured

    def _save(self, path: Path, task: Any, schema: type, ms: float, result: Any) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        entry = {
            "setup": self.setup,
            "task": str(task),
            "schema": schema.__name__,
            "latency_ms": round(ms),
            "output": result.model_dump(mode="json"),
        }
        path.write_text(json.dumps(entry, indent=2) + "\n")
