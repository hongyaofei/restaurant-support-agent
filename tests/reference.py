"""Expected values computed straight from the CSV file.

This module must not import support_agent: it is the second calculation that
the tests compare the package against.
"""

import csv
from datetime import datetime
from pathlib import Path

CSV_PATH = Path(__file__).resolve().parent.parent / "raw_data" / "restaurant_orders.csv"

KNOWN_STATUSES = {"Pending", "Preparing", "Out for Delivery", "Delivered", "Cancelled"}


def raw_rows() -> list[dict[str, str]]:
    with open(CSV_PATH, encoding="utf-8", newline="") as file:
        header, *lines = list(csv.reader(file))
    return [dict(zip(header, line)) for line in lines]


def records() -> list[dict[str, str]]:
    """Rows with exact copies removed."""
    unique = []
    for row in raw_rows():
        if row not in unique:
            unique.append(row)
    return unique


def key(row: dict[str, str]) -> str:
    """Order ID, or the customer ID for a row without one."""
    return row["order_id"] or row["customer_id"]


def flagged_fields(row: dict[str, str]) -> set[str]:
    fields = set()
    if row["order_id"] == "":
        fields.add("order_id")
    if row["order_status"] not in KNOWN_STATUSES:
        fields.add("order_status")
    total = float(row["order_total_usd"])
    if total < 0:
        fields.add("order_total_usd")
    if total >= 0 and float(row["refunded_amount_usd"]) > total:
        fields.add("refunded_amount_usd")
    # Timestamps share one fixed format, so text order is time order.
    if row["estimated_delivery_at"] < row["order_created_at"]:
        fields |= {"order_created_at", "estimated_delivery_at"}
    if row["order_status"] == "Delivered" and row["delivered_at"] == "":
        fields.add("delivered_at")
    return fields


def flags() -> dict[str, set[str]]:
    return {key(row): fields for row in records() if (fields := flagged_fields(row))}


def trusted_order_dates() -> list[str]:
    return sorted(
        row["order_created_at"][:10]
        for row in records()
        if "order_created_at" not in flagged_fields(row)
    )


def latest_recorded_time() -> str:
    """Latest trusted time of something that actually happened."""
    return max(
        row[column]
        for row in records()
        for column in ("order_created_at", "delivered_at")
        if column not in flagged_fields(row)
    )


def minutes_after_estimate(row: dict[str, str]) -> int | None:
    """Delivered time minus estimated time, if both exist and are trusted."""
    if not row["delivered_at"] or "estimated_delivery_at" in flagged_fields(row):
        return None
    return _minutes(row["estimated_delivery_at"], row["delivered_at"])


def minutes_since_estimate(row: dict[str, str]) -> int | None:
    """Snapshot time minus estimated time, for unfinished orders."""
    if row["order_status"] not in {"Pending", "Preparing", "Out for Delivery"}:
        return None
    return _minutes(row["estimated_delivery_at"], latest_recorded_time())


def _minutes(start: str, end: str) -> int:
    return round((datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds() / 60)


def column_value(row: dict[str, str], column: str) -> str:
    """The value a filter compares: the day for the order time."""
    return row[column][:10] if column == "order_created_at" else row[column]


def matching(column: str, value: str) -> list[str]:
    """Keys of the records whose trusted value equals the given one."""
    return [
        key(row)
        for row in records()
        if column not in flagged_fields(row) and column_value(row, column) == value
    ]


def statistic(metric: str, group_column: str | None = None) -> dict:
    """Expected value per group; the only key is None without grouping."""
    result = {}
    for row in records():
        group = row[group_column] if group_column else None
        flagged = flagged_fields(row)
        if metric == "order_count":
            result[group] = result.get(group, 0) + 1
        elif metric == "status_counts":
            counts = result.setdefault(group, dict.fromkeys(KNOWN_STATUSES, 0))
            if "order_status" not in flagged:
                counts[row["order_status"]] += 1
        else:
            column = {"total_sum": "order_total_usd", "refund_sum": "refunded_amount_usd"}[metric]
            cents = 0 if column in flagged else _cents(row[column])
            result[group] = result.get(group, 0) + cents
    return result


def cancelled_totals(group_column: str | None = None) -> dict:
    """Number and cents of cancelled orders per group; empty groups are absent."""
    result = {}
    for row in records():
        if row["order_status"] == "Cancelled":
            group = row[group_column] if group_column else None
            count, cents = result.get(group, (0, 0))
            result[group] = (count + 1, cents + _cents(row["order_total_usd"]))
    return result


def _cents(amount: str) -> int:
    return int(amount.replace(".", ""))
