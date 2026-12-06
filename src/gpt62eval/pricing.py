"""List prices per million tokens (Global Standard, short context, USD).

Source: Azure Retail Prices API (prices.azure.com), product "Azure OpenAI GPT6",
Sweden Central, Global Standard, short context, checked 2026-11-22. GPT-6.2 prices match
the Microsoft Foundry blog of 2026-11-17.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from gpt62eval.model_calls import ModelCall


@dataclass(frozen=True)
class Price:
    input_usd: float
    cached_input_usd: float
    output_usd: float
    # 30 minute cache write
    cache_write_usd: float


PRICES: dict[str, Price] = {
    "gpt-6.2-astra": Price(8.00, 0.40, 40.00, 10.00),
    "gpt-6-astra": Price(10.00, 1.00, 50.00, 12.50),
    "gpt-6.2-sol": Price(2.00, 0.10, 10.00, 2.50),
    "gpt-6.1-sol": Price(2.00, 0.10, 10.00, 2.50),
}

# Models that model router can pick (Claude and Fireworks need extra setup and are left out).
# Same source and region, checked 2026-12-06. Models without a cache write meter are billed
# at the input rate.
POOL_PRICES: dict[str, Price] = {
    "gpt-6.1-terra": Price(1.00, 0.05, 5.00, 1.25),
    "gpt-6-luna": Price(0.10, 0.01, 0.50, 0.125),
    "gpt-6-sol": Price(2.00, 0.20, 10.00, 2.50),
    "gpt-5.6-luna": Price(0.20, 0.02, 1.20, 0.25),
    "gpt-5.6-sol": Price(4.00, 0.40, 20.00, 5.00),
    "gpt-5.6-terra": Price(2.00, 0.20, 12.00, 2.50),
    "gpt-5.5": Price(5.00, 0.50, 30.00, 5.00),
    "gpt-5.4": Price(2.50, 0.25, 15.00, 2.50),
    "gpt-5.4-mini": Price(0.75, 0.075, 4.50, 0.75),
    "gpt-5.4-nano": Price(0.20, 0.02, 1.25, 0.20),
    "gpt-5.2": Price(1.75, 0.175, 14.00, 1.75),
    "gpt-5.1": Price(1.25, 0.125, 10.00, 1.25),
    "gpt-5": Price(1.25, 0.125, 10.00, 1.25),
    "gpt-5-mini": Price(0.25, 0.025, 2.00, 0.25),
    "gpt-5-nano": Price(0.05, 0.005, 0.40, 0.05),
    "mai-code-2-flash": Price(0.05, 0.005, 0.25, 0.05),
    "DeepSeek-V4.1-Flash": Price(0.30, 0.006, 1.20, 0.30),
}

# Meter "Model Routers GL 1M Tokens", charged on input tokens on top of the served model.
ROUTER_FEE_USD = 0.14
ROUTER_DEPLOYMENTS = ("router-balanced", "router-cost")

_PER = 1_000_000


class UnpricedModelError(LookupError):
    """The served model has no entry in the price tables."""


def cost_usd(
    model: str,
    input_tokens: int,
    cached_tokens: int,
    output_tokens: int,
    cache_write_tokens: int = 0,
) -> float:
    """Cached reads and cache writes are part of input_tokens and billed at their own rates."""
    if cached_tokens + cache_write_tokens > input_tokens:
        raise ValueError("cached and cache write tokens cannot exceed input_tokens")
    p = PRICES.get(model) or POOL_PRICES.get(model)
    if p is None:
        raise UnpricedModelError(f"no price for model {model}")
    plain = input_tokens - cached_tokens - cache_write_tokens
    return (
        plain * p.input_usd
        + cached_tokens * p.cached_input_usd
        + cache_write_tokens * p.cache_write_usd
        + output_tokens * p.output_usd
    ) / _PER


def router_fee_usd(deployment: str, calls: Sequence[ModelCall]) -> float:
    if deployment not in ROUTER_DEPLOYMENTS:
        return 0.0
    return sum(c.input_tokens for c in calls) * ROUTER_FEE_USD / _PER


def run_cost_usd(deployment: str, calls: Sequence[ModelCall]) -> float:
    """Every call is billed at the rate of the model that served it, plus the router fee."""
    models = sum(
        cost_usd(c.model, c.input_tokens, c.cached_tokens, c.output_tokens, c.cache_write_tokens)
        for c in calls
    )
    return models + router_fee_usd(deployment, calls)
