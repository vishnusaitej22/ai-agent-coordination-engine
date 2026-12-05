M3 – Tools and Utility Functions

1. Overview

The M3 module provides reusable Python utility functions for the AI Agent Coordination Engine. These tools support calculations, data retrieval, information search, external API communication and tool execution.

2. Available Tools

Calculation Tool

File: "calculation_tool.py"

Functions:

- "calculate_total(values)" – Calculates the total.
- "calculate_average(values)" – Calculates the average.
- "calculate_percentage(part, total)" – Calculates percentage.
- "calculate_weighted_score(criteria_scores, weights)" – Calculates weighted scores.
- "compare_options(options, weights)" – Compares and ranks options.

Database Tool

File: "database_tool.py"

Function:

- "retrieve_records(records, filters=None)" – Retrieves records matching filters.

Search Tool

File: "search_tool.py"

Function:

- "search_information(query, documents)" – Searches supplied documents for matching keywords.

Note: This implementation searches provided local documents; it does not perform live internet searches.

API Tool

File: "api_tool.py"

Function:

- "call_external_api(url, method="GET", params=None, payload=None, headers=None, timeout=10)" – Sends HTTP requests to external APIs.

Tool Registry

File: "tool_registry.py"

Functions:

- "get_tool(tool_name)" – Retrieves a registered tool.
- "list_tools()" – Lists available tools.
- "execute_tool(tool_name, **kwargs)" – Executes a registered tool.

3. Example Usage

from backend.tools.tool_registry import execute_tool

result = execute_tool(
    "calculate_weighted_score",
    criteria_scores={"cost": 80, "quality": 90},
    weights={"cost": 0.4, "quality": 0.6}
)

print(result)

Expected result:

86.0

4. Testing

Install pytest:

python -m pip install "pytest<9"

Run all backend tests from the project root:

python -m pytest backend/tests -v

Latest reported test result: 26 tests passed.

5. M5 Integration

The Decision Agent can use:

- "calculate_weighted_score()"
- "compare_options()"

These functions are available through direct imports or the Tool Registry.

Example:

from backend.tools.tool_registry import execute_tool

result = execute_tool(
    "compare_options",
    options={
        "Option A": {"cost": 80, "quality": 90},
        "Option B": {"cost": 90, "quality": 70}
    },
    weights={"cost": 0.4, "quality": 0.6}
)

6. Integration Notes

- Numerical calculations use deterministic Python functions.
- Tools are modular and reusable.
- API credentials should not be hardcoded.
- Tool execution errors should be handled by the calling agent.