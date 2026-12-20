"""Find the orders that match one condition."""

from datetime import date

from support_agent.data import STATUSES, Dataset, Note, Record, ToolResult, record_notes

# Condition name -> column
FIELDS = {
    "status": "order_status",
    "channel": "channel",
    "restaurant": "restaurant_id",
    "city": "city",
    "label": "support_issue",
    "date": "order_created_at",
}


def filter_orders(dataset: Dataset, field: str, value: str) -> ToolResult:
    if field not in FIELDS:
        return ToolResult({"error": "unknown field", "allowed": list(FIELDS)}, [])
    column = FIELDS[field]

    if field == "date":
        try:
            value = date.fromisoformat(value.strip()).isoformat()
        except ValueError:
            return ToolResult({"error": "not a single date", "allowed": "YYYY-MM-DD"}, [])
    else:
        allowed = STATUSES if field == "status" else sorted(
            {record.values[column] for record in dataset.records})
        by_lower = {name.lower(): name for name in allowed}
        if value.strip().lower() not in by_lower:
            return ToolResult({"error": "unknown value", "allowed": list(allowed)}, [])
        value = by_lower[value.strip().lower()]

    usable = [record for record in dataset.records if column not in record.flags]
    excluded = [record for record in dataset.records if column in record.flags]
    if field == "date":
        matches = [r for r in usable if r.values[column][:10] == value]
    else:
        matches = [r for r in usable if r.values[column] == value]

    order_ids = [r.values["order_id"] for r in matches if r.values["order_id"]]
    notes = [
        Note("condition", {"field": field, "value": value}),
        Note("id_list", {"count": len(matches), "ids": order_ids}),
        *exclusion_notes(excluded, column),
        *no_id_notes(matches),
    ]
    for record in matches:
        if record.values["order_id"]:
            notes += record_notes(record)
    if field == "label":
        notes.append(Note("label_meaning", {}))
    if field == "date":
        first, last = (day.isoformat() for day in dataset.date_coverage)
        if not first <= value <= last:
            notes.append(Note("date_coverage", {"first": first, "last": last}))

    # The model gets no ID list: code appends it to the reply.
    return ToolResult({"field": field, "value": value, "count": len(matches)}, notes)


def exclusion_notes(records: list[Record], column: str) -> list[Note]:
    """One note per record left out because this column is not trusted."""
    return [
        Note("excluded", {"id": r.values["order_id"], "field": column, "raw": r.values[column]})
        for r in records
    ]


def no_id_notes(records: list[Record]) -> list[Note]:
    customers = [r.values["customer_id"] for r in records if not r.values["order_id"]]
    if not customers:
        return []
    return [Note("no_id_record", {"count": len(customers), "customer": ", ".join(customers)})]
