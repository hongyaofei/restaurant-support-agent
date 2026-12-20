import hashlib
import unittest

from support_agent import data
from tests import reference

# The decisions table in docs/data_validation_decisions.md, section 4.
# The record without an order ID is listed under its customer ID.
DOCUMENTED_FLAGS = {
    "T10001": {"order_status": ("Lost in Space", "unknown_status")},
    "T10002": {"order_total_usd": ("-12.00", "negative_total")},
    "T10004": {
        "order_created_at": ("2026-12-04T23:10:00", "estimate_before_order"),
        "estimated_delivery_at": ("2026-11-30T00:00:00", "estimate_before_order"),
    },
    "T10005": {"delivered_at": ("", "missing")},
    "T10006": {"refunded_amount_usd": ("9999.99", "refund_above_total")},
    "C00366": {"order_id": ("", "missing")},
}


def checksum():
    return hashlib.sha256(data.DATA_PATH.read_bytes()).hexdigest()


class DataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dataset = data.load()
        cls.by_key = {reference.key(r.values): r for r in cls.dataset.records}

    def test_record_count(self):
        self.assertEqual(len(reference.raw_rows()), 101)
        self.assertEqual(len(self.dataset.records), 100)
        self.assertEqual(len(self.by_key), 100)

    def test_values_equal_raw_file(self):
        self.assertEqual([r.values for r in self.dataset.records], reference.records())

    def test_flags_match_documented_set(self):
        actual = {
            key: {name: (flag.raw, flag.reason) for name, flag in record.flags.items()}
            for key, record in self.by_key.items()
            if record.flags
        }
        self.assertEqual(actual, DOCUMENTED_FLAGS)
        self.assertEqual({k: set(v) for k, v in actual.items()}, reference.flags())

    def test_contradicting_times_both_untrusted(self):
        record = self.dataset.by_order_id["T10004"]
        self.assertIsNone(record.trusted("order_created_at"))
        self.assertIsNone(record.trusted("estimated_delivery_at"))
        self.assertEqual(record.trusted("delivered_at"), "2026-12-04T23:36:00")
        self.assertEqual(record.trusted("order_total_usd"), "125.33")

    def test_identical_rows_merged(self):
        merged = {
            reference.key(r.values): r.merged_rows
            for r in self.dataset.records
            if r.merged_rows > 1
        }
        self.assertEqual(merged, {"T10007": 2})

    def test_record_without_order_id(self):
        self.assertNotIn("", self.dataset.by_order_id)
        self.assertEqual(len(self.dataset.by_order_id), 99)
        (record,) = self.dataset.by_customer_id["C00366"]
        self.assertEqual(record.values["order_id"], "")

    def test_customer_index_holds_every_record(self):
        indexed = sum(len(group) for group in self.dataset.by_customer_id.values())
        self.assertEqual(indexed, 100)

    def test_date_coverage(self):
        dates = reference.trusted_order_dates()
        first, last = self.dataset.date_coverage
        self.assertEqual((first.isoformat(), last.isoformat()), (dates[0], dates[-1]))

    def test_snapshot_is_latest_recorded_time(self):
        self.assertEqual(data.SNAPSHOT.isoformat(), reference.latest_recorded_time())

    def test_loading_does_not_change_the_file(self):
        before = checksum()
        data.load()
        self.assertEqual(checksum(), before)


if __name__ == "__main__":
    unittest.main()
