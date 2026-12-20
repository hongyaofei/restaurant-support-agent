"""Look up one order by order ID or customer ID."""

from datetime import datetime

from support_agent.data import SNAPSHOT, Dataset, Record, ToolResult, record_notes

UNFINISHED = ("Pending", "Preparing", "Out for Delivery")
TIME_FIELDS = ("order_created_at", "estimated_delivery_at", "delivered_at")


def normalise(text: str) -> str:
    """Ignore case, surrounding spaces and a leading "#"; nothing else."""
    return text.strip().removeprefix("#").strip().upper()


def lookup(dataset: Dataset, text: str) -> ToolResult:
    wanted = normalise(text)
    if wanted in dataset.by_order_id:
        records = (dataset.by_order_id[wanted],)
    else:
        records = dataset.by_customer_id.get(wanted, ())

    if not records:
        return ToolResult({"not_found": wanted}, [])

    notes = [note for record in records for note in record_notes(record)]
    if len(records) == 1:
        return ToolResult(order_view(records[0]), notes)
    order_ids = [record.values["order_id"] for record in records]
    return ToolResult({"customer_id": wanted, "choose": order_ids}, notes)


def order_view(record: Record) -> dict:
    """Trusted values and computed facts. Flagged fields are only named."""
    order = {}
    for field, value in record.values.items():
        if field in record.flags:
            continue
        if field in TIME_FIELDS and value:
            value = show_time(datetime.fromisoformat(value))
        order[field] = value or None
    return {
        "order": order,
        "unavailable_fields": list(record.flags),
        "facts": facts(record),
    }


def facts(record: Record) -> dict:
    """Values computed by code, only from trusted fields."""
    result = {}
    estimated = record.trusted("estimated_delivery_at")
    if not estimated:
        return result
    estimated = datetime.fromisoformat(estimated)

    if delivered := record.trusted("delivered_at"):
        minutes = int((datetime.fromisoformat(delivered) - estimated).total_seconds() // 60)
        relation = "after" if minutes > 0 else "before" if minutes < 0 else "same time"
        result["delivered_compared_with_estimate"] = {
            "minutes": abs(minutes), "relation": relation}

    if record.trusted("order_status") in UNFINISHED:
        result["snapshot_time"] = show_time(SNAPSHOT)
        if SNAPSHOT > estimated:
            passed = SNAPSHOT - estimated
            hours, seconds = divmod(passed.seconds, 3600)
            result["time_since_estimate"] = {
                "days": passed.days, "hours": hours, "minutes": seconds // 60}
    return result


def show_time(value: datetime) -> str:
    return value.strftime("%Y-%m-%d %H:%M")
