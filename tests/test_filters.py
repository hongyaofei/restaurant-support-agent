import inspect
import unittest

from support_agent import data, texts
from support_agent.filters import FIELDS, filter_orders
from tests import reference

NO_ID_CUSTOMER = "C00366"


class FiltersTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dataset = data.load()
        # Every (condition, value) pair that occurs in the data, "Lost in Space" aside.
        cls.pairs = []
        for field, column in FIELDS.items():
            values = {
                reference.column_value(row, column)
                for row in reference.records()
                if column not in reference.flagged_fields(row)
            }
            cls.pairs += [(field, value) for value in sorted(values)]

    def run_filter(self, field, value):
        return filter_orders(self.dataset, field, value)

    def notes(self, result, kind):
        return [note.params for note in result.notes if note.kind == kind]

    def lines(self, result, lang):
        return [texts.render(note, lang) for note in result.notes]

    def test_count_and_ids_match_reference(self):
        self.assertEqual({field for field, _ in self.pairs}, set(FIELDS))
        for field, value in self.pairs:
            with self.subTest(field=field, value=value):
                expected = reference.matching(FIELDS[field], value)
                self.assertTrue(expected)
                result = self.run_filter(field, value)
                self.assertEqual(
                    result.view, {"field": field, "value": value, "count": len(expected)})
                (listed,) = self.notes(result, "id_list")
                self.assertEqual(listed["count"], len(expected))
                self.assertEqual(listed["ids"], [k for k in expected if k != NO_ID_CUSTOMER])
                self.assertEqual(
                    self.notes(result, "condition"), [{"field": field, "value": value}])

    def test_every_record_is_in_one_group_or_excluded(self):
        for field in FIELDS:
            with self.subTest(field=field):
                results = [self.run_filter(f, v) for f, v in self.pairs if f == field]
                counted = sum(result.view["count"] for result in results)
                excluded = len(self.notes(results[0], "excluded"))
                self.assertEqual(counted + excluded, 100)

    def test_single_condition_only(self):
        self.assertEqual(
            list(inspect.signature(filter_orders).parameters), ["dataset", "field", "value"])
        rejected = [
            ("status,channel", "Pending"),
            ("customer_id", "C00001"),
            ("status", "Pending, Preparing"),
            ("date", "2026-12-01 to 2026-12-03"),
        ]
        for field, value in rejected:
            with self.subTest(field=field, value=value):
                result = self.run_filter(field, value)
                self.assertIn("error", result.view)
                self.assertEqual(result.notes, [])

    def test_unknown_value_returns_allowed_values(self):
        self.assertEqual(
            self.run_filter("channel", "Telegram").view["allowed"],
            ["App", "Fax", "POS", "Phone", "Web"])
        # The invalid status in the data is not offered as a value.
        self.assertEqual(
            self.run_filter("status", "Lost in Space").view["allowed"], list(data.STATUSES))
        for value in ("14/12/2026", "2026-13-01", "today", ""):
            with self.subTest(value=value):
                self.assertEqual(self.run_filter("date", value).view["allowed"], "YYYY-MM-DD")

    def test_value_ignores_case_and_spaces(self):
        self.assertEqual(
            self.run_filter("status", " out for delivery "),
            self.run_filter("status", "Out for Delivery"))

    def test_data_note_lists_merges_and_exclusions(self):
        for field, value in self.pairs:
            with self.subTest(field=field, value=value):
                result = self.run_filter(field, value)
                keys = reference.matching(FIELDS[field], value)
                excluded = {note["id"] for note in self.notes(result, "excluded")}
                self.assertEqual(
                    excluded, {"status": {"T10001"}, "date": {"T10004"}}.get(field, set()))
                self.assertEqual(
                    self.notes(result, "merged"),
                    [{"id": "T10007", "rows": 2}] if "T10007" in keys else [])

    def test_merge_note(self):
        line = "T10007 在原始数据中有 2 行完全相同的记录，已合并为一个订单。"
        self.assertIn(line, self.lines(self.run_filter("label", "Missing Item"), "zh"))
        self.assertNotIn(line, self.lines(self.run_filter("label", "Billing"), "zh"))

    def test_record_without_id_counted_and_named(self):
        for field, value in self.pairs:
            with self.subTest(field=field, value=value):
                result = self.run_filter(field, value)
                included = NO_ID_CUSTOMER in reference.matching(FIELDS[field], value)
                self.assertEqual(
                    self.notes(result, "no_id_record"),
                    [{"count": 1, "customer": NO_ID_CUSTOMER}] if included else [])
        lines = self.lines(self.run_filter("city", "Brooklyn"), "en")
        self.assertIn("Records without an order ID: 1 (customer C00366).", lines)

    def test_status_filter_excludes_untrusted(self):
        for status in data.STATUSES:
            result = self.run_filter("status", status)
            with self.subTest(status=status):
                self.assertIn(
                    "未计入 T10001：订单状态的记录值“Lost in Space”异常。", self.lines(result, "zh"))
                self.assertIn(
                    'T10001 is not included: its recorded status "Lost in Space" is unreliable.',
                    self.lines(result, "en"))

    def test_date_filter_excludes_untrusted(self):
        for day in ("2026-12-04", "2026-12-10", "2030-01-01"):
            result = self.run_filter("date", day)
            with self.subTest(day=day):
                self.assertNotIn("T10004", self.notes(result, "id_list")[0]["ids"])
                self.assertIn(
                    "未计入 T10004：下单时间的记录值“2026-12-04 23:10”异常。",
                    self.lines(result, "zh"))

    def test_date_outside_coverage(self):
        for day in ("2026-11-30", "2026-12-15"):
            with self.subTest(day=day):
                result = self.run_filter("date", day)
                self.assertEqual(result.view["count"], 0)
                lines = self.lines(result, "zh")
                self.assertEqual(lines[:2], [f"条件：下单日期 = {day}", "共 0 条"])
                self.assertIn("数据中的下单日期为 2026-12-01 至 2026-12-14。", lines)
                self.assertEqual(self.lines(result, "en")[1], "Matching orders (0)")
        for day in ("2026-12-01", "2026-12-14"):
            with self.subTest(day=day):
                self.assertEqual(self.notes(self.run_filter("date", day), "date_coverage"), [])

    def test_flagged_orders_carry_notes(self):
        flagged = set(reference.flags()) - {NO_ID_CUSTOMER}
        for field, value in self.pairs:
            with self.subTest(field=field, value=value):
                noted = {n["id"] for n in self.notes(self.run_filter(field, value), "flagged_record")}
                self.assertEqual(
                    noted, flagged & set(reference.matching(FIELDS[field], value)))

    def test_label_note(self):
        for field, value in self.pairs:
            with self.subTest(field=field, value=value):
                found = self.notes(self.run_filter(field, value), "label_meaning")
                self.assertEqual(len(found), 1 if field == "label" else 0)

    def test_label_none_is_literal_text(self):
        result = self.run_filter("label", "None")
        self.assertEqual(result.view["count"], 71)
        self.assertEqual(len(self.notes(result, "id_list")[0]["ids"]), 70)

    def test_list_lines(self):
        result = self.run_filter("status", "Cancelled")
        self.assertEqual(self.lines(result, "zh")[:2],
                         ["条件：状态 = Cancelled", "共 3 条：T103、T10067、T10017"])
        self.assertEqual(self.lines(result, "en")[:2],
                         ["Filter: status = Cancelled", "Matching orders (3): T103, T10067, T10017"])


if __name__ == "__main__":
    unittest.main()
