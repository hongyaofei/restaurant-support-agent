"""One fixed next step for each kind of customer issue."""

from support_agent.data import Note, ToolResult

# In the order of the table in section 6 of docs/requirements.md (R-7).
CATEGORIES = (
    "refund_or_billing",
    "missing_or_wrong_item",
    "not_received_or_late",
    "food_quality",
    "other",
)


def next_steps(categories: list[str]) -> ToolResult:
    if not set(categories) <= set(CATEGORIES):
        return ToolResult({"error": "unknown category", "allowed": list(CATEGORIES)}, [])
    return ToolResult({"next_step_added": True}, [
        Note("next_step", {"category": name}) for name in CATEGORIES if name in categories])
