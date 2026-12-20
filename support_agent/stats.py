"""Order counts and amount totals, for all orders or per group."""

from decimal import Decimal

from support_agent.data import (
    STATUSES, Dataset, Note, Record, ToolResult, exclusion_notes, no_id_notes)

# Metric -> the column it depends on; a count of orders depends on none.
METRICS = {
    "order_count": None,
    "status_counts": "order_status",
    "total_sum": "order_total_usd",
    "refund_sum": "refunded_amount_usd",
}

# Grouping -> column
GROUPS = {"none": None, "restaurant": "restaurant_id", "channel": "channel", "city": "city"}


def statistics(dataset: Dataset, metric: str, group_by: str = "none") -> ToolResult:
    if metric not in METRICS:
        return ToolResult({"error": "unknown metric", "allowed": list(METRICS)}, [])
    if group_by not in GROUPS:
        return ToolResult({"error": "unknown group", "allowed": list(GROUPS)}, [])

    # A record is left out only if the column this metric uses is not trusted.
    column = METRICS[metric]
    included = [r for r in dataset.records if column not in r.flags]
    excluded = [r for r in dataset.records if column in r.flags]

    group_column = GROUPS[group_by]
    if group_column is None:
        groups = {None: included}
    else:
        names = sorted({r.values[group_column] for r in dataset.records})
        groups = {n: [r for r in included if r.values[group_column] == n] for n in names}

    values = [{"group": name, "value": compute(records, metric)}
              for name, records in groups.items()]
    notes = [
        Note("stat_values", {"metric": metric, "group_by": group_by, "values": values}),
        *exclusion_notes(excluded, column),
        *no_id_notes(included),
        *[Note("merged", {"id": r.values["order_id"], "rows": r.merged_rows})
          for r in included if r.merged_rows > 1],
    ]
    if metric == "total_sum":
        for name, records in groups.items():
            notes += cancelled_notes(records, group_by, name)

    # The model gets no values: code appends them to the reply.
    return ToolResult({"metric": metric, "group_by": group_by}, notes)


def compute(records: list[Record], metric: str):
    if metric == "order_count":
        return len(records)
    if metric == "status_counts":
        found = [r.values["order_status"] for r in records]
        return {status: found.count(status) for status in STATUSES}
    return amount_sum(records, METRICS[metric])


def amount_sum(records: list[Record], column: str) -> str:
    return str(sum((Decimal(r.values[column]) for r in records), Decimal("0.00")))


def cancelled_notes(records: list[Record], group_by: str, group: str | None) -> list[Note]:
    """Cancelled orders inside a sum of order totals, and those that might be."""
    place = {"group_by": group_by, "group": group}
    notes = []
    cancelled = [r for r in records if r.trusted("order_status") == "Cancelled"]
    if cancelled:
        notes.append(Note("cancelled_in_sum", {
            **place, "count": len(cancelled),
            "amount": amount_sum(cancelled, "order_total_usd")}))
    for record in records:
        if "order_status" in record.flags:
            notes.append(Note("unknown_status_in_sum", {**place, "id": record.values["order_id"]}))
    return notes
