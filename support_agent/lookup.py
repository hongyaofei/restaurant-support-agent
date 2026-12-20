"""Find IDs in a message; look up one order by order ID or customer ID."""

import re
from datetime import datetime

from support_agent.data import SNAPSHOT, Dataset, Record, ToolResult, record_notes

UNFINISHED = ("Pending", "Preparing", "Out for Delivery")
TIME_FIELDS = ("order_created_at", "estimated_delivery_at", "delivered_at")
ID_TOKEN = re.compile(r"(?<![A-Za-z0-9])[TC][0-9]+(?![A-Za-z0-9])", re.IGNORECASE)
ID_ONLY = re.compile(
    r"\W*(?:订单号是|订单号|客户号是|客户号|order\s+number\s+is|order\s+ID|customer\s+ID)?\W*"
    r"(?<![A-Za-z0-9])([TC][0-9]+)\W*", re.IGNORECASE)


def extract_ids(text: str) -> tuple[list[str], list[str]]:
    """Order IDs and customer IDs in the text, each listed once. An ID need not
    exist in the data, so that a wrong one can be answered with "not found"."""
    found = list(dict.fromkeys(token.upper() for token in ID_TOKEN.findall(text)))
    return [i for i in found if i[0] == "T"], [i for i in found if i[0] == "C"]


def id_only(text: str) -> str | None:
    """The ID, if the message is one ID and nothing else apart from punctuation
    and a fixed prefix such as "订单号是" or "order number is"."""
    found = ID_ONLY.fullmatch(text)
    return found.group(1).upper() if found else None


def lookup_ids(dataset: Dataset, text: str) -> list[str]:
    """The IDs this message may look up: its order IDs or, without any, its
    customer IDs. The customer of a record without an order ID always counts."""
    order_ids, customer_ids = extract_ids(text)
    if not order_ids:
        return customer_ids
    return order_ids + [c for c in customer_ids if any(
        not record.values["order_id"] for record in dataset.by_customer_id.get(c, ()))]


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
