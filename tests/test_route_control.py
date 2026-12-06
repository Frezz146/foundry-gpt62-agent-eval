from gpt62eval.route_control import CASES, build_requests, response_tools, to_markdown


async def test_tools_come_from_the_real_mcp_server():
    tools = await response_tools()
    assert {t["name"] for t in tools} == {
        "escalate_to_human",
        "get_delivery_status",
        "get_order",
        "issue_refund",
    }
    assert all(t["type"] == "function" and "properties" in t["parameters"] for t in tools)


def test_refund_cases_differ_only_in_the_tools():
    requests = build_requests([{"type": "function", "name": "get_order"}])
    without = requests["refund agent, no tools"]
    with_tools = requests["refund agent, with tools"]
    assert with_tools == without | {"tools": [{"type": "function", "name": "get_order"}]}
    assert list(requests) == list(CASES)


def test_markdown_counts_served_models_per_case_and_deployment():
    rows = [
        {"deployment": "router-cost", "case": "greeting", "model": "gpt-6-luna"},
        {"deployment": "router-cost", "case": "greeting", "model": "gpt-6-luna"},
        {"deployment": "router-cost", "case": "greeting", "model": "gpt-5.6-luna"},
    ]
    assert "| greeting | gpt-6-luna (2), gpt-5.6-luna (1) |" in to_markdown(rows)
