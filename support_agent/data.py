"""Load the order data and mark which fields can be trusted.

The file is only ever read: nothing is repaired, filled in or generated.
The checks are the ones listed in docs/data_validation_decisions.md.
"""

import csv
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

DATA_PATH = Path(__file__).resolve().parent.parent / "raw_data" / "restaurant_orders.csv"

# "Now" for the agent: the latest actual event recorded in the data.
SNAPSHOT = datetime(2026, 12, 14, 18, 50)

STATUSES = ("Pending", "Preparing", "Out for Delivery", "Delivered", "Cancelled")


@dataclass(frozen=True)
class Flag:
    field: str   # column name
    raw: str     # value as in the file, "" if missing
    reason: str  # "missing", "unknown_status", "negative_total",
                 # "refund_above_total" or "estimate_before_order"


@dataclass(frozen=True)
class Record:
    values: dict[str, str]  # the columns as read, never changed
    flags: dict[str, Flag]  # by column name; a column without a flag is trusted
    merged_rows: int = 1    # number of identical rows behind this record

    def trusted(self, field: str) -> str | None:
        """The recorded value, or None if the field is flagged."""
        return None if field in self.flags else self.values[field]


@dataclass(frozen=True)
class Note:
    """Something code adds to the reply; texts.py turns it into a sentence."""
    kind: str
    params: dict


@dataclass
class ToolResult:
    view: dict         # what the model sees
    notes: list[Note]  # what code appends to the reply


@dataclass(frozen=True)
class Dataset:
    records: tuple[Record, ...]
    by_order_id: dict[str, Record]
    by_customer_id: dict[str, tuple[Record, ...]]
    date_coverage: tuple[date, date]  # first and last trusted order date


def check(row: dict[str, str]) -> dict[str, Flag]:
    """Return the flags for one row."""
    flags = {}

    def flag(field, reason):
        flags[field] = Flag(field, row[field], reason)

    if not row["order_id"]:
        flag("order_id", "missing")
    if row["order_status"] not in STATUSES:
        flag("order_status", "unknown_status")

    total = Decimal(row["order_total_usd"])
    if total < 0:
        flag("order_total_usd", "negative_total")
    elif Decimal(row["refunded_amount_usd"]) > total:
        flag("refunded_amount_usd", "refund_above_total")

    created = datetime.fromisoformat(row["order_created_at"])
    estimated = datetime.fromisoformat(row["estimated_delivery_at"])
    if estimated < created:
        # Neither value is impossible on its own, so neither is preferred.
        flag("order_created_at", "estimate_before_order")
        flag("estimated_delivery_at", "estimate_before_order")

    if row["order_status"] == "Delivered" and not row["delivered_at"]:
        flag("delivered_at", "missing")

    return flags


def record_notes(record: Record) -> list[Note]:
    """The data notes that belong to one record."""
    notes = []
    if record.flags:
        notes.append(Note("flagged_record", {
            "id": record.values["order_id"],
            "customer": record.values["customer_id"],
            "flags": [vars(flag) for flag in record.flags.values()],
        }))
    if record.merged_rows > 1:
        notes.append(Note("merged", {
            "id": record.values["order_id"], "rows": record.merged_rows}))
    return notes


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


def load(path: Path = DATA_PATH) -> Dataset:
    with open(path, encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))

    # Rows identical in every column become one record (first-seen order is kept).
    copies = Counter(tuple(row.items()) for row in rows)
    records = tuple(
        Record(values=dict(items), flags=check(dict(items)), merged_rows=count)
        for items, count in copies.items()
    )

    by_order_id = {}
    by_customer_id = {}
    for record in records:
        if record.values["order_id"]:
            by_order_id[record.values["order_id"]] = record
        customer = record.values["customer_id"]
        by_customer_id[customer] = by_customer_id.get(customer, ()) + (record,)

    dates = [
        datetime.fromisoformat(value).date()
        for record in records
        if (value := record.trusted("order_created_at"))
    ]
    return Dataset(records, by_order_id, by_customer_id, (min(dates), max(dates)))
