from decimal import Decimal

from trace_nexus.llm.catalog import GEMINI, LLAMA, MODELS, QWEN, cost_usd


def test_catalog_uses_the_contract_model_ids() -> None:
    assert set(MODELS) == {
        "gemini-3.5-flash-lite",
        "meta-llama/llama-3.3-70b-instruct",
        "qwen/qwen3-32b",
    }
    assert GEMINI.provider == "google"
    assert LLAMA.provider == QWEN.provider == "openrouter"


def test_gemini_output_cap_leaves_room_for_thinking() -> None:
    assert GEMINI.max_output_tokens == 1712  # about 1200 answer + 512 thinking
    assert LLAMA.max_output_tokens == QWEN.max_output_tokens == 800


def test_cost_is_priced_per_million_tokens() -> None:
    assert cost_usd(GEMINI, 1_000_000, 0) == Decimal("0.30")
    assert cost_usd(GEMINI, 0, 1_000_000) == Decimal("2.50")
    assert cost_usd(QWEN, 2000, 500) == Decimal("0.00016") + Decimal("0.00014")
    assert cost_usd(LLAMA, 0, 0) == 0
