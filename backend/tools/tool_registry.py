"""M3 Tool Registry - makes tools available to agents """

from backend.tools.calculation_tool import (
    calculate_total,
    calculate_average,
    calculate_percentage,
    calculate_weighted_score,
    compare_options,
)

from backend.tools.database_tool import retrieve_records

from backend.tools.search_tool import search_information

from backend.tools.api_tool import call_external_api


TOOL_REGISTRY = {
    "calculate_total": calculate_total,
    "calculate_average": calculate_average,
    "calculate_percentage": calculate_percentage,
    "calculate_weighted_score": calculate_weighted_score,
    "compare_options": compare_options,
    "retrieve_records": retrieve_records,
    "search_information": search_information,
    "call_external_api": call_external_api,
}


def get_tool(tool_name):
    """Retrieve a registered tool by its name."""

    if tool_name not in TOOL_REGISTRY:
        raise ValueError(f"Tool not found: {tool_name}")

    return TOOL_REGISTRY[tool_name]


def list_tools():
    """Return all available tool names."""

    return list(TOOL_REGISTRY.keys())


def execute_tool(tool_name, **kwargs):
    """Execute a registered tool with supplied parameters."""

    tool = get_tool(tool_name)
    return tool(**kwargs)
