"""One real call per model, to check the providers outside the tests. Costs about $0.001.

Run from the repo root (keys come from .env; nothing here prints them):
    uv run python apps/api/scripts/llm_smoke.py [--model MODEL_ID] [raw_responses.json]

Prints model, latency, tokens, cost and whether the reply validated; for Qwen, whether it
stayed in non-thinking mode. The optional path saves the raw response bodies, to compare with
the fixtures in apps/api/tests/fixtures/llm/.
"""

import argparse
import json
import time
from pathlib import Path
from typing import Literal

import httpx
from pydantic import BaseModel, ValidationError

from trace_nexus.llm import providers
from trace_nexus.llm.catalog import MODELS, QWEN, cost_usd
from trace_nexus.llm.providers import ProviderError, call_model


class SmokeAnswer(BaseModel):
    risk_band: Literal["low", "medium", "high"]
    reason: str


MESSAGES = [
    {"role": "system", "content": "You triage Ethereum fraud alerts. Be brief."},
    {
        "role": "user",
        "content": "An address received 12 ETH from an OFAC-sanctioned mixer 3 hours ago and "
        "forwarded it to 40 new addresses. Give its risk band and a one-sentence reason.",
    },
]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", choices=list(MODELS), help="call only this model")
    parser.add_argument("raw_path", nargs="?", type=Path, help="save raw response bodies here")
    args = parser.parse_args()
    raw: dict[str, object] = {}

    def keep(response: httpx.Response) -> None:
        response.read()
        raw[str(response.request.url.path)] = response.json()

    providers._http = httpx.Client(timeout=30.0, event_hooks={"response": [keep]})
    schema = SmokeAnswer.model_json_schema()
    print(f"{'model':36} {'ms':>6} {'in':>5} {'out':>5} {'cost_usd':>10}  result")
    for model in MODELS.values():
        if args.model and model.id != args.model:
            continue
        raw.clear()
        start = time.monotonic()
        try:
            result = call_model(model, MESSAGES, schema)
        except ProviderError as exc:
            print(f"{model.id:36} failed: {exc.code} ({exc})")
            continue
        ms = int((time.monotonic() - start) * 1000)
        list_cost = cost_usd(model, result.input_tokens, result.output_tokens)
        cost = result.cost_usd if result.cost_usd is not None else list_cost
        try:
            SmokeAnswer.model_validate_json(result.text)
            verdict = "valid"
        except ValidationError:
            verdict = f"INVALID: {result.text[:120]!r}"
        print(
            f"{model.id:36} {ms:>6} {result.input_tokens:>5} {result.output_tokens:>5} "
            f"{cost:>10.6f}  {verdict}"
        )
        body = next(iter(raw.values()), {})
        if model == QWEN:
            message = (body.get("choices") or [{}])[0].get("message", {})  # type: ignore[union-attr]
            thinking = bool(message.get("reasoning")) or "<think>" in (message.get("content") or "")
            print(f"{'':36} qwen thinking: {'YES' if thinking else 'no'}")
        if args.raw_path:
            path = args.raw_path
            saved = json.loads(path.read_text()) if path.exists() else {}
            path.write_text(json.dumps(saved | {model.id: body}, indent=2))


if __name__ == "__main__":
    main()
