# Data Validation Findings and Decisions

**Project:** Restaurant Customer Support AI Agent
**Status:** Draft v0.2, basis for the Data Validation Report
**Date:** 2026-12-18, updated 2026-12-19
**Dataset:** `raw_data/restaurant_orders.csv` (101 rows, 14 columns). The file is never modified.

**Provenance.** The checks were run on the raw file on 2026-12-18 with a throwaway script (two checks had a script bug on the first run, were fixed and re-run; only the corrected results are reported). The handling decisions are recorded in Section 4. The script was not saved, so these numbers are not yet reproducible by a third party: the checks are to be reimplemented as a reusable validation tool in a later phase, and the numbers must be reconfirmed when it first runs.

---

## 1. What "data validation" means in this project

Validation is **detecting and recording** whether each record and field can be trusted before the agent uses it. It does **not** change data.

| Layer | Question | Example in this dataset |
|---|---|---|
| Record level | Can this row be used at all? | Duplicate row, missing order ID |
| Field level | Which fields in this row can be relied on? | T10004: order time and estimated time are untrusted, the rest is trusted |
| Semantic level | Does a field mean what its name suggests? | `support_issue`: the data does not say what the label means |

## 2. Principles

1. **Never repair, impute, estimate or generate data.** The original file is untouched; no filled-in times, corrected amounts or invented IDs.
2. **Trust standard.** A field is untrusted only if (a) its value is impossible, (b) it contradicts another field in the same row, or (c) it contradicts a stable pattern in the rest of the data (for example, in every other row a delivered time exists only on Delivered orders). **Rarity alone is not enough.** A **missing** value is recorded as missing, not as a contradiction.
3. **Trust is field level.** An untrusted field does not make the whole record unusable. A question or statistic is affected only if it uses an untrusted field.
4. **Reporting anomalies.** How answers report an anomaly is defined in `docs/requirements.md` (ANS-4, DAT-5, DAT-12).
5. **Duplicates.** Only rows that are identical in all 14 fields are merged.
6. **Data notes on statistics** are defined in `docs/requirements.md` (ANS-5, STA-6).

### Check rules

These rules are applied when the data is loaded. They name no order ID.

| Check | Result | Matches |
|---|---|---|
| `order_id` is empty | `order_id` flagged missing; the record is kept | line 73 |
| `order_status` is not one of the statuses in V-1 | `order_status` untrusted | T10001 |
| `order_total_usd` is below 0 | `order_total_usd` untrusted | T10002 |
| `refunded_amount_usd` is above a trusted `order_total_usd` | `refunded_amount_usd` untrusted only: a refund above the total counts as an impossible refund value, so DAT-7 does not apply | T10006 |
| `estimated_delivery_at` is before `order_created_at` | both untrusted | T10004 |
| Status is Delivered and `delivered_at` is empty | `delivered_at` flagged missing | T10005 |
| All 14 fields of two rows are identical | merged into one order | T10007 |

An empty `delivered_at` on any other status is not flagged. Only the kinds of anomaly found in this dataset are checked (KL-9).

---

## 3. Findings: checks run on the raw file

Counts in this section are **raw rows** (101 rows, before the duplicate T10007 row is merged). Counts in Section 4 are after the merge.

| Category | Check | Result |
|---|---|---|
| **A. Structure** | Column count, fields per row, whitespace, timestamp format | **Pass.** 14 columns, 101 rows, each row has 14 fields, no leading or trailing spaces, all timestamps are ISO `YYYY-MM-DDTHH:MM:SS` |
| **B. Completeness** | Blank values | `order_id` blank in 1 row (line 73). `delivered_at` blank in 34 rows: 33 are expected (30 unfinished and 3 cancelled orders), **1 is unexpected** (T10005, status Delivered) |
| **C. Format** | Value patterns | Order IDs: 3 rows `T` + 3 digits (T101–T103), 97 rows `T` + 5 digits, 1 blank. Amounts all have two decimals. Customer IDs `C` + 5 digits, store IDs `R` + 3 digits, `item_count` integer 1–9, all valid |
| **D. Domain** | Categorical values | `order_status`: Delivered 67, Pending 11, Preparing 10, Out for Delivery 9, Cancelled 3, `Lost in Space` 1. `payment_status`: Paid 98, Voided 2, Refunded 1. `channel`: App 27, Web 27, POS 25, Phone 21, Fax 1. Store-to-city mapping is one-to-one and consistent |
| **E. Range** | Amount limits | `order_total_usd` ranges from -12.00 (T10002, the only value at or below zero) to 219.51. `refunded_amount_usd` reaches 9999.99 (T10006), the only refund above its order total |
| **F. Key and duplicates** | Uniqueness | T10007 appears twice (lines 29 and 51) with **all 14 fields identical**. One row has no order ID (line 73). IDs T10001–T10096 are all present with no gaps, so the missing ID cannot be inferred from the sequence |
| **G. Cross-field** | Consistency inside a row | Estimated time before order time: T10004 (line 88). Delivered time before order time: none. Status Delivered without delivered time: T10005 (line 62). Delivered time present but status not Delivered: T10001 (line 11). Refund above zero: T103 (status Refunded, 19.90, consistent) and T10006 (status Paid, 9999.99, inconsistent). Cancelled with Paid: none. Refunded with zero refund: none |

---

## 4. Decisions per record (2026-12-18)

| Order | CSV line | Field | Raw value | Reason | Decision |
|---|---|---|---|---|---|
| **T10001** | 11 | `order_status` | `Lost in Space` | Not a meaningful order state; every other row uses one of 5 statuses; the row has a delivered time, and delivered time otherwise appears only on Delivered orders | Status **untrusted**. `delivered_at` (2026-12-13 05:27) **stays trusted**: plausible, consistent with the trusted order and estimated times. It is 20 minutes before the estimate; delivery cannot be confirmed (ANS-4, DAT-12). Status counts leave the order out |
| **T10002** | 55 | `order_total_usd` | `-12.00` | Impossible value (amount below zero) | Amount **untrusted**; all other fields trusted |
| **T10003** | 100 | `channel` | `Fax` | Rare, but no evidence of a problem; the row is otherwise consistent | **Trusted**. Recorded as an observation only |
| **T10004** | 88 | `order_created_at`, `estimated_delivery_at` | 2026-12-04T23:10, 2026-11-30T00:00 | The estimate is about 5 days before the order time; it is unknown which of the two is wrong | **Both untrusted** (a contradiction between two present values). Other fields, including `delivered_at` and the amount, stay trusted |
| **T10005** | 62 | `delivered_at` | (empty) | Status is Delivered but the time is missing; all 65 other Delivered orders (66 rows before the merge) have one; nothing contradicts the status | `delivered_at` marked **missing**; status stays trusted. Lateness cannot be computed |
| **T10006** | 63 | `refunded_amount_usd` | `9999.99` | About 66 times the order total (150.59); all 96 other Paid orders (97 rows before the merge) have refund 0.00. The payment status is not distrusted: its apparent conflict with the refund is explained by the impossible refund value | Refund **untrusted**; total, payment status and delivery fields stay trusted. The agent cannot say whether a refund exists |
| **T10007** | 29, 51 | (whole row) | identical rows | All 14 fields identical | **Merge into one order** (DAT-8, ANS-5) |
| **No order ID** | 73 | `order_id` | (empty) | Cannot be recovered from the ID sequence | **Keep the record, identified by customer C00366** (the only record of that customer). **No order ID is generated** (DAT-9, ANS-4) |

After the merge the dataset has **100 records**. Six records have field-level flags (T10001, T10002, T10004, T10005, T10006 and the blank-ID row). T10007 carries a merge note, and T10003 carries only an observation. The other 92 records have no flag.

---

## 5. Assumptions and limits

| ID | Statement |
|---|---|
| V-1 | The data has no data dictionary. The sets of allowed values are inferred from the data: statuses Pending, Preparing, Out for Delivery, Delivered, Cancelled; payments Paid, Refunded, Voided; channels App, Web, Phone, POS, Fax |
| V-2 | "Impossible" and "valid" are our definitions, not the client's. They are written here so they can be explained |
| V-3 | The estimated delivery time is treated as the promised time (inferred from the field name) |
| V-4 | Amounts are in US dollars (inferred from the field name) |

## 6. Follow-up decisions

| # | Item | Decision |
|---|---|---|
| 1 | Statistical definitions | See `docs/requirements.md`: STA-3, ANS-5 |
| 2 | Use of the `support_issue` label | See `docs/requirements.md`: FLT-8, FLT-9, FS-2 |
| 3 | Unfinished orders past their estimated time | See `docs/requirements.md`: ORD-4, ORD-5 |
