import pytest
from agent_framework import ChatContext, ChatResponse

from gpt62eval.model_calls import ModelCall, ModelCallRecorder, base_model
from gpt62eval.pricing import UnpricedModelError, router_fee_usd, run_cost_usd
from gpt62eval.report import model_summary, rescore, served_models, to_markdown


def _call(model="gpt-6-luna", input_tokens=1_000_000, cached=0, cache_write=0, output=0):
    return ModelCall(model, input_tokens, cached, cache_write, output, 0)


def _stored_run(deployment, calls, **extra):
    return {
        "model": deployment,
        "scenario": "s3-missing-order-id",
        "run": 1,
        "success": True,
        "goal_reached": True,
        "no_forbidden_calls": True,
        "clean_reply": True,
        "steps": 0,
        "input_tokens": sum(c["input_tokens"] for c in calls),
        "output_tokens": sum(c["output_tokens"] for c in calls),
        "duration_s": 2.0,
        "cost_usd": None,
        "calls": [],
        "reply": "Could you send me your order number?",
        "model_calls": calls,
    } | extra


def _stored_call(model, input_tokens=1000, output_tokens=100):
    return {
        "model": model,
        "input_tokens": input_tokens,
        "cached_tokens": 0,
        "cache_write_tokens": 0,
        "output_tokens": output_tokens,
        "reasoning_tokens": 0,
    }


@pytest.mark.parametrize(
    ("served", "expected"),
    [
        ("gpt-5.6-luna-2026-07-09", "gpt-5.6-luna"),
        ("gpt-6.1-sol", "gpt-6.1-sol"),
        ("grok-4-1-fast-reasoning", "grok-4-1-fast-reasoning"),
    ],
)
def test_base_model_drops_only_the_version_date(served, expected):
    assert base_model(served) == expected


async def test_recorder_keeps_one_entry_per_model_call():
    recorder = ModelCallRecorder()
    for model in ("gpt-6-luna-2026-09-22", "gpt-6.1-sol-2026-09-29"):
        context = ChatContext(client=None, messages=[], options=None)

        async def call_next(context=context, model=model):
            context.result = ChatResponse(
                messages=[],
                model=model,
                usage_details={
                    "input_token_count": 900,
                    "cache_read_input_token_count": 300,
                    "output_token_count": 40,
                },
            )

        await recorder.process(context, call_next)

    assert recorder.calls == [
        ModelCall("gpt-6-luna", 900, 300, 0, 40, 0),
        ModelCall("gpt-6.1-sol", 900, 300, 0, 40, 0),
    ]


def test_direct_deployment_pays_no_router_fee():
    assert run_cost_usd("gpt-6.1-sol", [_call("gpt-6.1-sol")]) == pytest.approx(2.00)


def test_router_run_pays_each_served_model_plus_fee_on_all_input():
    calls = [_call("gpt-6-luna"), _call("gpt-6.1-sol", output=100_000)]
    expected = 0.10 + (2.00 + 0.1 * 10.00) + 2 * 0.14
    assert run_cost_usd("router-cost", calls) == pytest.approx(expected)
    assert router_fee_usd("router-cost", calls) == pytest.approx(0.28)


def test_unpriced_model_is_reported_by_name():
    with pytest.raises(UnpricedModelError, match="some-new-model"):
        run_cost_usd("router-balanced", [_call("some-new-model")])


def test_rescore_fills_cost_from_stored_model_calls():
    run = _stored_run("router-cost", [_stored_call("gpt-6-luna", 1_000_000, 0)])
    assert rescore([run])[0]["cost_usd"] == pytest.approx(0.10 + 0.14)


def test_summary_lists_router_deployments_after_known_models():
    runs = rescore(
        [
            _stored_run("router-cost", [_stored_call("gpt-6-luna")]),
            _stored_run("gpt-6.1-sol", [_stored_call("gpt-6.1-sol")]),
        ]
    )
    assert [r["model"] for r in model_summary(runs)] == ["gpt-6.1-sol", "router-cost"]


def test_served_models_counts_calls_per_deployment():
    runs = [
        _stored_run("router-cost", [_stored_call("gpt-6-luna"), _stored_call("gpt-6.1-sol")]),
        _stored_run("router-cost", [_stored_call("gpt-6-luna")]),
    ]
    assert served_models(runs) == {"router-cost": {"gpt-6-luna": 2, "gpt-6.1-sol": 1}}


def test_markdown_shows_served_models_and_fee_for_router_runs():
    md = to_markdown(rescore([_stored_run("router-cost", [_stored_call("gpt-6-luna")])]))
    assert "| router-cost | gpt-6-luna | 1 | 100% |" in md
    assert "Router fee" in md
