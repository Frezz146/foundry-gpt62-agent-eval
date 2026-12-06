"""Control: does model router vary its choice at all, and what do tools change?

Sends single requests without an agent loop and records only which model answered.

Usage: uv run --env-file .env python -m gpt62eval.route_control --runs 5
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
from collections import Counter
from pathlib import Path
from typing import Any

from azure.identity import AzureCliCredential, get_bearer_token_provider
from openai import OpenAI

from gpt62eval.agent import INSTRUCTIONS
from gpt62eval.backend import OrderBackend
from gpt62eval.mcp_server import build_server
from gpt62eval.model_calls import base_model
from gpt62eval.pricing import ROUTER_DEPLOYMENTS
from gpt62eval.scenarios import SCENARIOS

_REFUND = {
    "instructions": INSTRUCTIONS,
    "input": SCENARIOS["s1-partial-refund"].customer_message,
}

# case name: (request, with tools)
CASES: dict[str, tuple[dict[str, Any], bool]] = {
    "greeting": ({"input": "Say hello."}, False),
    "classification": (
        {"input": "Is this review positive or negative? 'Great mug, love it.' One word."},
        False,
    ),
    "math proof": (
        {"input": "Prove that there are infinitely many primes congruent to 3 mod 4."},
        False,
    ),
    "refund agent, no tools": (_REFUND, False),
    "refund agent, with tools": (_REFUND, True),
    "short question, with tools": ({"input": "Where is order 4711?"}, True),
}


async def response_tools() -> list[dict[str, Any]]:
    server = build_server(OrderBackend(SCENARIOS["s1-partial-refund"]))
    return [
        {
            "type": "function",
            "name": t.name,
            "description": t.description,
            "parameters": t.input_schema,
        }
        for t in await server.list_tools()
    ]


def build_requests(tools: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {
        name: request | ({"tools": tools} if with_tools else {})
        for name, (request, with_tools) in CASES.items()
    }


def to_markdown(rows: list[dict[str, Any]]) -> str:
    deployments = list(dict.fromkeys(r["deployment"] for r in rows))
    out = ["| Request | " + " | ".join(deployments) + " |", "|---" * (len(deployments) + 1) + "|"]
    for case in dict.fromkeys(r["case"] for r in rows):
        cells = []
        for d in deployments:
            counts = Counter(r["model"] for r in rows if r["case"] == case and r["deployment"] == d)
            cells.append(", ".join(f"{m} ({n})" for m, n in counts.most_common()))
        out.append(f"| {case} | " + " | ".join(cells) + " |")
    return "\n".join(out)


def main(runs: int, out: Path) -> None:
    client = OpenAI(
        base_url=os.environ["FOUNDRY_OPENAI_BASE_URL"],
        api_key=get_bearer_token_provider(AzureCliCredential(), "https://ai.azure.com/.default"),
    )
    requests = build_requests(asyncio.run(response_tools()))
    rows = []
    for n in range(1, runs + 1):
        for case, request in requests.items():
            for deployment in ROUTER_DEPLOYMENTS:
                response = client.responses.create(model=deployment, **request)
                model = base_model(response.model)
                rows.append({"deployment": deployment, "case": case, "run": n, "model": model})
    out.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    print(to_markdown(rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--out", type=Path, default=Path("results/router-control.jsonl"))
    a = parser.parse_args()
    main(a.runs, a.out)
