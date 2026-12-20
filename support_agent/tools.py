"""The tools the model can call: their schemas, argument checks and dispatch.

No tool can change an order. The only one that writes is report_food_safety,
which appends to a local log.
"""

from dataclasses import dataclass
from pathlib import Path

from support_agent import escalation
from support_agent.advice import CATEGORIES, next_steps
from support_agent.data import STATUSES, Dataset, ToolResult
from support_agent.filters import FIELDS, filter_orders
from support_agent.lookup import lookup, lookup_ids, normalise
from support_agent.quality import list_issues
from support_agent.stats import GROUPS, METRICS, statistics


@dataclass
class Turn:
    """What the tools need to know about the current message."""
    dataset: Dataset
    session: str
    number: int
    message: str
    previous_message: str | None = None  # only if passed to the model with this one
    case: str | None = None              # this message's food-safety record
    needs_id: bool = False               # that record still lacks an order
    escalation_log: Path = escalation.LOG_PATH


def schema(name: str, description: str, properties: dict, required: tuple = ()) -> dict:
    return {"name": name, "description": description, "input_schema": {
        "type": "object", "properties": properties, "required": list(required),
        "additionalProperties": False}}


SCHEMAS = [
    schema(
        "lookup_order",
        "Look up one order by the order ID (T...) or customer ID (C...) written in the current "
        "message. Returns the recorded values, the fields that are unavailable because they "
        "cannot be relied on, and computed times. If a customer has several orders, returns "
        "their order IDs to choose from. If the message has no ID, ask for it instead of "
        "calling this tool.",
        {"id": {"type": "string", "description": "The ID exactly as in the message"}},
        ("id",)),
    schema(
        "filter_orders",
        "Find which orders match one condition. Combined conditions and date ranges are not "
        "supported. The condition, the count and the order IDs are added to the reply "
        "automatically, so do not repeat them.",
        {
            "field": {"type": "string", "enum": list(FIELDS),
                      "description": "label is the support_issue column; date is the order date"},
            "value": {"type": "string", "description":
                      f"status: {', '.join(STATUSES)}. channel: App, Fax, POS, Phone, Web. "
                      "restaurant: R001 to R005. "
                      "city: Brooklyn, Hoboken, Jersey City, New York, Newark. "
                      "label: Billing, Food Quality, Late Delivery, Missing Item, None. "
                      "date: YYYY-MM-DD."},
        },
        ("field", "value")),
    schema(
        "get_statistics",
        "Count orders or add up amounts over all orders, or per restaurant, channel or city. "
        "No averages, ratios, trends or delivery-timing statistics. The values are added to the "
        "reply automatically and are not returned to you. Call once per metric.",
        {
            "metric": {"type": "string", "enum": list(METRICS), "description":
                       "order_count: number of orders. status_counts: orders per status. "
                       "total_sum: sum of order totals. refund_sum: sum of refunds."},
            "group_by": {"type": "string", "enum": list(GROUPS)},
        },
        ("metric",)),
    schema(
        "list_data_issues",
        "List the order records with unreliable or missing data, and why. The list is added to "
        "the reply automatically. Use it for questions about data quality, not about one order.",
        {}),
    schema(
        "get_next_step",
        "Get the fixed next step when the asker describes a problem with an order, for every "
        "category that applies. It is added to the reply automatically. This does not record, "
        "log or report the problem. Judge by what "
        "the asker says, never by the support_issue label. Not for a plain request for "
        "information, and not for food safety.",
        {"categories": {"type": "array", "items": {"type": "string", "enum": list(CATEGORIES)}}},
        ("categories",)),
    schema(
        "report_food_safety",
        "Call this when the asker describes or asks about harm or a health risk from food: "
        "illness symptoms, allergic reaction, foreign object, contamination, spoilage or "
        "undercooked food. When in doubt, call it. Food that is only cold, late, missing or "
        "not tasty is not food safety. The record is simulated; its case number is added to the "
        "reply automatically.",
        {}),
]


def run(name: str, args: dict, turn: Turn) -> ToolResult:
    """Run one tool call. A wrong call returns an error the model can act on."""
    if error := check_call(name, args):
        return ToolResult(error, [])
    if name == "lookup_order":
        return lookup_order(args["id"], turn)
    if name == "filter_orders":
        return filter_orders(turn.dataset, args["field"], args["value"])
    if name == "get_statistics":
        return statistics(turn.dataset, args["metric"], args.get("group_by", "none"))
    if name == "list_data_issues":
        return list_issues(turn.dataset)
    if name == "get_next_step":
        return next_steps(args["categories"])
    record_food_safety(turn)
    return ToolResult({"recorded": True}, [])


def check_call(name: str, args: dict) -> dict | None:
    """Check names and types. Unknown values are reported by the tools themselves."""
    expected = {tool["name"]: tool["input_schema"] for tool in SCHEMAS}
    if name not in expected:
        return {"error": "unknown tool", "allowed": list(expected)}
    properties = expected[name]["properties"]
    if not set(expected[name]["required"]) <= set(args) <= set(properties):
        return {"error": "wrong arguments", "allowed": list(properties)}
    for key, value in args.items():
        if properties[key]["type"] == "string":
            valid = isinstance(value, str)
        else:
            valid = (isinstance(value, list) and value != []
                     and all(isinstance(item, str) for item in value))
        if not valid:
            return {"error": f"wrong type for {key}", "allowed": properties[key]["type"]}
    return None


def lookup_order(wanted: str, turn: Turn) -> ToolResult:
    """Only the one ID in the current message can be looked up."""
    ids = lookup_ids(turn.dataset, turn.message)
    if len(ids) > 1:
        return ToolResult({"rejected": "the message has more than one ID"}, [])
    if not ids:
        return ToolResult({"rejected": "the message has no ID; ask for the order ID"}, [])
    if normalise(wanted) != ids[0]:
        return ToolResult({"rejected": "only the ID in the message can be looked up"}, [])
    return lookup(turn.dataset, ids[0])


def record_food_safety(turn: Turn) -> None:
    """Write this message's record, at most once, whoever detected it."""
    if turn.case is None:
        turn.case, turn.needs_id = escalation.record(
            turn.dataset, turn.message, turn.session, turn.number,
            turn.previous_message, turn.escalation_log)
