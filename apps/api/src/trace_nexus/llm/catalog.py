"""The three models the gateway can call, with their limits and list prices."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

Provider = Literal["google", "openrouter"]
MILLION = Decimal(1_000_000)


@dataclass(frozen=True)
class Model:
    id: str
    provider: Provider
    input_usd_per_m: Decimal  # USD per 1M input tokens
    output_usd_per_m: Decimal  # USD per 1M output tokens (Gemini bills thinking as output)
    max_output_tokens: int
    context_tokens: int


# Gemini counts thinking against maxOutputTokens: 1,200 for the answer plus 512 for thinking.
GEMINI = Model("gemini-2.5-flash", "google", Decimal("0.30"), Decimal("2.50"), 1712, 1_048_576)
LLAMA = Model(
    "meta-llama/llama-3.3-70b-instruct",
    "openrouter",
    Decimal("0.10"),
    Decimal("0.32"),
    800,
    131_072,
)
QWEN = Model("qwen/qwen3-32b", "openrouter", Decimal("0.08"), Decimal("0.28"), 800, 40_960)

MODELS = {model.id: model for model in (GEMINI, LLAMA, QWEN)}


def cost_usd(model: Model, input_tokens: int, output_tokens: int) -> Decimal:
    return (input_tokens * model.input_usd_per_m + output_tokens * model.output_usd_per_m) / MILLION
