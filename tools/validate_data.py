"""Offline data validation: recompute the figures behind the handling decisions.

Run from the project root:

    .venv/bin/python -m tools.validate_data

It reads the raw CSV and writes docs/data_validation_report.md.
"""

import csv
import hashlib
import re
from collections import Counter
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from support_agent import data

REPORT_PATH = Path(__file__).resolve().parent.parent / "docs" / "data_validation_report.md"

REASONS = {
    "missing": "the value is missing",
    "unknown_status": "not one of the order statuses",
    "negative_total": "an order total cannot be below zero",
    "refund_above_total": "the refund is above the order total",
    "estimate_before_order": "the estimated time is before the order time",
}


def read_rows(path):
    """Return the header and (line number, cells) for every data row."""
    with open(path, encoding="utf-8", newline="") as file:
        reader = csv.reader(file)
        header = next(reader)
        return header, [(reader.line_num, cells) for cells in reader]


def when(text):
    return datetime.fromisoformat(text)


def name(row):
    return row["order_id"] or f"no order ID, customer {row['customer_id']}"


def listing(items):
    return ", ".join(items) if items else "none"


def tally(values):
    return ", ".join(f"{value} {count}" for value, count in Counter(values).most_common())


def table(head, body):
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    lines += ["| " + " | ".join(str(cell) for cell in row) + " |" for row in body]
    return lines


def raw_checks(header, raw):
    """Checks on the file as it is, before duplicate rows are merged."""
    rows = [(line, dict(zip(header, cells))) for line, cells in raw]
    values = [row for _, row in rows]

    def where(condition):
        return listing([f"{name(row)} (line {line})" for line, row in rows if condition(row)])

    def mismatches(column, pattern):
        return sum(1 for row in values if not re.fullmatch(pattern, row[column]))

    time_columns = ("order_created_at", "estimated_delivery_at", "delivered_at")
    bad_times = sum(
        1
        for row in values
        for column in time_columns
        if row[column] and not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d", row[column])
    )
    blanks = {c: sum(1 for row in values if not row[c]) for c in header}
    id_shapes = [
        "blank" if not row["order_id"]
        else "T + 3 digits" if re.fullmatch(r"T\d{3}", row["order_id"])
        else "T + 5 digits" if re.fullmatch(r"T\d{5}", row["order_id"])
        else "other"
        for row in values
    ]
    totals = [Decimal(row["order_total_usd"]) for row in values]
    refunds = [Decimal(row["refunded_amount_usd"]) for row in values]
    items = [int(row["item_count"]) for row in values]

    stores = {row["restaurant_id"] for row in values}
    cities = {row["city"] for row in values}
    pairs = {(row["restaurant_id"], row["city"]) for row in values}
    one_to_one = len(pairs) == len(stores) == len(cities)

    lines_by_row = {}
    for line, cells in raw:
        lines_by_row.setdefault(tuple(cells), []).append(line)
    duplicates = [
        f"{name(dict(zip(header, cells)))} on lines {' and '.join(map(str, found))}"
        for cells, found in lines_by_row.items()
        if len(found) > 1
    ]
    distinct = [dict(zip(header, cells)) for cells in lines_by_row]
    id_counts = Counter(row["order_id"] for row in distinct if row["order_id"])
    conflicting = [order_id for order_id, count in id_counts.items() if count > 1]
    numbers = sorted({int(i[1:]) for i in id_counts if re.fullmatch(r"T\d{5}", i)})
    gaps = sorted(set(range(numbers[0], numbers[-1] + 1)) - set(numbers))

    checks = [
        ("Structure", "Columns", len(header)),
        ("Structure", "Data rows", len(rows)),
        ("Structure", "Rows with a different number of fields",
         sum(1 for _, cells in raw if len(cells) != len(header))),
        ("Structure", "Values with leading or trailing spaces",
         sum(1 for _, cells in raw for cell in cells if cell != cell.strip())),
        ("Structure", "Timestamps not in `YYYY-MM-DDTHH:MM:SS`", bad_times),
        ("Completeness", "Blank values per column",
         listing([f"`{c}` {n}" for c, n in blanks.items() if n])),
        ("Completeness", "Rows with a blank order ID", where(lambda r: not r["order_id"])),
        ("Completeness", "Blank `delivered_at` by status",
         tally(r["order_status"] for r in values if not r["delivered_at"])),
        ("Format", "Order ID shapes", tally(id_shapes)),
        ("Format", "Amounts without two decimals",
         mismatches("order_total_usd", r"-?\d+\.\d\d")
         + mismatches("refunded_amount_usd", r"-?\d+\.\d\d")),
        ("Format", "Customer IDs not `C` + 5 digits", mismatches("customer_id", r"C\d{5}")),
        ("Format", "Store IDs not `R` + 3 digits", mismatches("restaurant_id", r"R\d{3}")),
        ("Format", "`item_count` range", f"{min(items)} to {max(items)}"),
        ("Domain", "`order_status`", tally(r["order_status"] for r in values)),
        ("Domain", "`payment_status`", tally(r["payment_status"] for r in values)),
        ("Domain", "`channel`", tally(r["channel"] for r in values)),
        ("Domain", "Store to city is one to one", "yes" if one_to_one else "no"),
        ("Range", "`order_total_usd`", f"{min(totals)} to {max(totals)}"),
        ("Range", "Order totals at or below zero",
         where(lambda r: Decimal(r["order_total_usd"]) <= 0)),
        ("Range", "Largest refund", max(refunds)),
        ("Range", "Refunds above an order total of zero or more",
         where(lambda r: Decimal(r["refunded_amount_usd"]) > Decimal(r["order_total_usd"])
               and Decimal(r["order_total_usd"]) >= 0)),
        ("Duplicates", "Rows identical in all columns", listing(duplicates)),
        ("Duplicates", "Order IDs shared by different rows", listing(conflicting)),
        ("Duplicates", f"Gaps in T{numbers[0]} to T{numbers[-1]}",
         listing([f"T{n}" for n in gaps])),
        ("Cross-field", "Estimated time before order time",
         where(lambda r: when(r["estimated_delivery_at"]) < when(r["order_created_at"]))),
        ("Cross-field", "Delivered time before order time",
         where(lambda r: r["delivered_at"]
               and when(r["delivered_at"]) < when(r["order_created_at"]))),
        ("Cross-field", "Status Delivered without a delivered time",
         where(lambda r: r["order_status"] == "Delivered" and not r["delivered_at"])),
        ("Cross-field", "Delivered time on a status other than Delivered",
         where(lambda r: r["delivered_at"] and r["order_status"] != "Delivered")),
        ("Cross-field", "Refunds above zero",
         listing([f"{name(r)}: {r['order_status']}, {r['payment_status']}, "
                  f"{r['refunded_amount_usd']}"
                  for r in values if Decimal(r["refunded_amount_usd"]) > 0])),
        ("Cross-field", "Cancelled and Paid",
         where(lambda r: r["order_status"] == "Cancelled" and r["payment_status"] == "Paid")),
        ("Cross-field", "Refunded with a zero refund",
         where(lambda r: r["payment_status"] == "Refunded"
               and Decimal(r["refunded_amount_usd"]) == 0)),
    ]
    return table(("Category", "Check", "Result"), checks)


def supporting_figures(dataset):
    """The numbers quoted as reasons for the decisions on flagged records."""
    figures = []
    for record in dataset.records:
        row = record.values
        reasons = {flag.reason for flag in record.flags.values()}

        if "unknown_status" in reasons and row["delivered_at"]:
            early = when(row["estimated_delivery_at"]) - when(row["delivered_at"])
            figures.append(f"{name(row)}: delivered time is "
                           f"{int(early.total_seconds() // 60)} minutes before the estimate.")
        if "estimate_before_order" in reasons:
            gap = when(row["order_created_at"]) - when(row["estimated_delivery_at"])
            figures.append(f"{name(row)}: estimate is {gap.days} days "
                           f"{gap.seconds // 3600} hours {gap.seconds % 3600 // 60} minutes "
                           "before the order time.")
        if "delivered_at" in record.flags:
            others = [r for r in dataset.records
                      if r.values["order_status"] == "Delivered" and r is not record]
            timed = [r for r in others if r.values["delivered_at"]]
            figures.append(f"{name(row)}: {len(timed)} of {len(others)} other Delivered orders "
                           f"have a delivered time ({sum(r.merged_rows for r in timed)} rows).")
        if "refund_above_total" in reasons:
            ratio = Decimal(row["refunded_amount_usd"]) / Decimal(row["order_total_usd"])
            others = [r for r in dataset.records
                      if r.values["payment_status"] == row["payment_status"] and r is not record]
            zero = [r for r in others if Decimal(r.values["refunded_amount_usd"]) == 0]
            figures.append(f"{name(row)}: refund is {ratio:.1f} times the order total "
                           f"{row['order_total_usd']}; {len(zero)} of {len(others)} other "
                           f"{row['payment_status']} orders have refund 0.00 "
                           f"({sum(r.merged_rows for r in zero)} rows).")
        if "order_id" in record.flags:
            count = len(dataset.by_customer_id[row["customer_id"]])
            figures.append(f"Record without an order ID: customer {row['customer_id']} "
                           f"has {count} record(s).")
    return [f"- {figure}" for figure in figures]


def flagged_records(dataset, header, raw):
    body = []
    for record in dataset.records:
        cells = [record.values[column] for column in header]
        line = next(number for number, found in raw if found == cells)
        for flag in record.flags.values():
            body.append((name(record.values), line, f"`{flag.field}`",
                         f"`{flag.raw}`" if flag.raw else "(empty)", REASONS[flag.reason]))
    return table(("Order", "CSV line", "Field", "Raw value", "Reason"), body)


def build_report(path=data.DATA_PATH):
    header, raw = read_rows(path)
    dataset = data.load(path)
    flagged = sum(1 for record in dataset.records if record.flags)
    merged = [f"{name(r.values)} ({r.merged_rows} rows)"
              for r in dataset.records if r.merged_rows > 1]
    lines = [
        "# Data Validation Report",
        "",
        "Generated by `.venv/bin/python -m tools.validate_data`. Do not edit by hand.",
        "How the findings are handled, and why, is in `data_validation_decisions.md`.",
        "",
        f"- Source: `raw_data/{path.name}`, read only",
        f"- SHA-256: `{hashlib.sha256(path.read_bytes()).hexdigest()}`",
        f"- Raw rows: {len(raw)}; records after merging identical rows: {len(dataset.records)}",
        f"- Records with field flags: {flagged}; without: {len(dataset.records) - flagged}",
        f"- Merged: {listing(merged)}",
        "",
        "## Checks on the raw file",
        "",
        "Counts in this section are raw rows.",
        "",
        *raw_checks(header, raw),
        "",
        "## Flagged fields",
        "",
        *flagged_records(dataset, header, raw),
        "",
        "## Figures supporting the decisions",
        "",
        "Counts are records after the merge unless rows are named.",
        "",
        *supporting_figures(dataset),
        "",
    ]
    return "\n".join(lines)


def main():
    REPORT_PATH.write_text(build_report(), encoding="utf-8")
    print(f"Report written to {REPORT_PATH}")


if __name__ == "__main__":
    main()
