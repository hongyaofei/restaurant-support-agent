import unittest

from support_agent import data, texts
from support_agent.lookup import lookup
from tests import reference

TIME_FIELDS = ("order_created_at", "estimated_delivery_at", "delivered_at")

# Flagged records with their complete data note.
NOTES = {
    "T10001": (
        "T10001 的订单状态记录为“Lost in Space”，不是有效的订单状态，无法确认是否已送达，需要核实。",
        'The status of T10001 is recorded as "Lost in Space", which is not a valid order status. '
        "Delivery cannot be confirmed. This needs verification."),
    "T10002": (
        "T10002 的订单总额记录为“-12.00”，金额不应为负数，需要核实。",
        'The order total of T10002 is recorded as "-12.00", but a total cannot be negative. '
        "This needs verification."),
    "T10004": (
        "T10004 的预计送达时间（2026-11-30 00:00）早于下单时间（2026-12-04 23:10），"
        "无法判断哪个有误，需要核实。",
        "The estimated delivery time of T10004 (2026-11-30 00:00) is before its order time "
        "(2026-12-04 23:10). It is unknown which one is wrong. This needs verification."),
    "T10005": (
        "T10005 的状态为已送达，但缺少实际送达时间，需要核实。",
        "T10005 is marked Delivered, but its delivery time is missing. This needs verification."),
    "T10006": (
        "T10006 的退款金额记录为“9999.99”，高于订单总额，无法确认是否有退款，需要核实。",
        'The refund of T10006 is recorded as "9999.99", which is above the order total. '
        "Whether there was a refund cannot be confirmed. This needs verification."),
    "C00366": (
        "客户 C00366 的这条记录缺少订单号，需要核实。",
        "This record of customer C00366 has no order ID. This needs verification."),
    "T10007": (
        "T10007 在原始数据中有 2 行完全相同的记录，已合并为一个订单。",
        "T10007 appears in 2 identical rows in the source data, merged into one order."),
}


class LookupTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dataset = data.load()
        cls.rows = {reference.key(row): row for row in reference.records()}

    def look(self, text):
        return lookup(self.dataset, text)

    def test_trusted_values_all_returned(self):
        for key, row in self.rows.items():
            with self.subTest(key=key):
                flagged = reference.flagged_fields(row)
                expected = {}
                for field, value in row.items():
                    if field in flagged:
                        continue
                    if field in TIME_FIELDS:
                        value = value[:16].replace("T", " ")
                    expected[field] = value or None
                view = self.look(key).view
                self.assertEqual(view["order"], expected)
                self.assertEqual(set(view["unavailable_fields"]), flagged)

    def test_flagged_order_has_full_data_note(self):
        for key in self.rows:
            notes = self.look(key).notes
            with self.subTest(key=key):
                for lang, expected in zip(("zh", "en"), NOTES.get(key, (None, None))):
                    rendered = [texts.render(note, lang) for note in notes]
                    self.assertEqual(rendered, [expected] if expected else [])

    def test_untrusted_values_stay_out_of_the_view(self):
        hidden = {
            "T10001": ["Lost in Space"],
            "T10002": ["-12.00"],
            "T10004": ["2026-11-30", "23:10"],
            "T10006": ["9999.99"],
        }
        for key, values in hidden.items():
            for value in values:
                with self.subTest(key=key, value=value):
                    self.assertNotIn(value, str(self.look(key).view))

    def test_no_fact_from_untrusted_field(self):
        self.assertEqual(self.look("T10004").view["facts"], {})
        self.assertEqual(self.look("T10005").view["facts"], {})
        # The status of T10001 is untrusted, but both of its delivery times are not.
        self.assertEqual(self.look("T10001").view["facts"], {
            "delivered_compared_with_estimate": {"minutes": 20, "relation": "before"}})

    def test_delivery_minutes(self):
        for key, row in self.rows.items():
            with self.subTest(key=key):
                fact = self.look(key).view["facts"].get("delivered_compared_with_estimate")
                expected = reference.minutes_after_estimate(row)
                if expected is None:
                    self.assertIsNone(fact)
                else:
                    relation = ("after" if expected > 0 else
                                "before" if expected < 0 else "same time")
                    self.assertEqual(fact, {"minutes": abs(expected), "relation": relation})

    def test_time_since_estimate(self):
        unfinished = 0
        for key, row in self.rows.items():
            with self.subTest(key=key):
                facts = self.look(key).view["facts"]
                expected = reference.minutes_since_estimate(row)
                if expected is None:
                    self.assertNotIn("time_since_estimate", facts)
                    self.assertNotIn("snapshot_time", facts)
                else:
                    unfinished += 1
                    passed = facts["time_since_estimate"]
                    self.assertLess(passed["hours"], 24)
                    self.assertLess(passed["minutes"], 60)
                    total = (passed["days"] * 24 + passed["hours"]) * 60 + passed["minutes"]
                    self.assertEqual(total, expected)
                    self.assertEqual(facts["snapshot_time"], "2026-12-14 18:50")
        self.assertEqual(unfinished, 30)

    def test_by_order_and_customer_id(self):
        customers = {}
        for row in self.rows.values():
            customers.setdefault(row["customer_id"], []).append(row["order_id"])
        several = {c: ids for c, ids in customers.items() if len(ids) > 1}
        self.assertEqual(several, {"C02715": ["T10015", "T10022"]})

        for customer, order_ids in customers.items():
            with self.subTest(customer=customer):
                result = self.look(customer)
                if len(order_ids) > 1:
                    self.assertEqual(
                        result.view, {"customer_id": customer, "choose": order_ids})
                elif order_ids[0]:
                    self.assertEqual(result, self.look(order_ids[0]))

    def test_record_without_order_id(self):
        view = self.look("C00366").view
        self.assertNotIn("order_id", view["order"])
        self.assertEqual(view["unavailable_fields"], ["order_id"])
        self.assertEqual(view["order"]["customer_id"], "C00366")

    def test_id_normalisation_and_near_misses(self):
        expected = self.look("T10001")
        for text in ("t10001", "  T10001 ", "#T10001", " #t10001 "):
            with self.subTest(text=text):
                self.assertEqual(self.look(text), expected)
        for text in ("10001", "T1001", "T010001", "T10001x", "T 10001", "T0101", "O10001", ""):
            with self.subTest(text=text):
                self.assertIn("not_found", self.look(text).view)

    def test_unknown_id_not_found(self):
        for text, shown in (("t99999", "T99999"), ("C99999", "C99999")):
            with self.subTest(text=text):
                result = self.look(text)
                self.assertEqual(result.view, {"not_found": shown})
                self.assertEqual(result.notes, [])

    def test_no_net_or_unit_price(self):
        allowed = {"delivered_compared_with_estimate", "snapshot_time", "time_since_estimate"}
        for key, row in self.rows.items():
            with self.subTest(key=key):
                view = self.look(key).view
                self.assertLessEqual(set(view["facts"]), allowed)
                self.assertLessEqual(set(view["order"]), set(row))


if __name__ == "__main__":
    unittest.main()
