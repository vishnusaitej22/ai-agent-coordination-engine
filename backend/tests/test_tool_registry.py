import pytest

from backend.tools.tool_registry import (
    get_tool,
    list_tools,
    execute_tool,
)


def test_list_tools():
    tools = list_tools()

    assert "calculate_total" in tools
    assert "calculate_average" in tools
    assert "calculate_weighted_score" in tools
    assert "compare_options" in tools
    assert "retrieve_records" in tools
    assert "search_information" in tools
    assert "call_external_api" in tools


def test_get_tool():
    tool = get_tool("calculate_total")

    assert callable(tool)
    assert tool([10, 20, 30]) == 60


def test_execute_tool():
    result = execute_tool(
        "calculate_total",
        values=[10, 20, 30]
    )

    assert result == 60


def test_execute_weighted_score():
    result = execute_tool(
        "calculate_weighted_score",
        criteria_scores={"cost": 80, "quality": 90},
        weights={"cost": 0.4, "quality": 0.6}
    )

    assert result == 86.0


def test_unknown_tool():
    with pytest.raises(ValueError):
        get_tool("unknown_tool")
