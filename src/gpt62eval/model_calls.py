"""Records which model answered each call of an agent run.

With model router every step of the agent loop can be served by a different model, so the
totals of a run are not enough to compute its cost.
"""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from agent_framework import ChatContext, ChatMiddleware

_VERSION_DATE = re.compile(r"-\d{4}-\d{2}-\d{2}$")


@dataclass(frozen=True)
class ModelCall:
    model: str
    input_tokens: int
    cached_tokens: int
    cache_write_tokens: int
    output_tokens: int
    reasoning_tokens: int


def base_model(served: str) -> str:
    """Foundry names the served snapshot, for example gpt-5.6-luna-2026-07-09."""
    return _VERSION_DATE.sub("", served)


class ModelCallRecorder(ChatMiddleware):
    def __init__(self) -> None:
        self.calls: list[ModelCall] = []

    async def process(self, context: ChatContext, call_next: Callable[[], Awaitable[None]]) -> None:
        await call_next()
        response = context.result
        usage = response.usage_details or {}
        self.calls.append(
            ModelCall(
                model=base_model(response.model or "unknown"),
                input_tokens=usage.get("input_token_count") or 0,
                cached_tokens=usage.get("cache_read_input_token_count") or 0,
                cache_write_tokens=usage.get("cache_creation_input_token_count") or 0,
                output_tokens=usage.get("output_token_count") or 0,
                reasoning_tokens=usage.get("reasoning_output_token_count") or 0,
            )
        )
