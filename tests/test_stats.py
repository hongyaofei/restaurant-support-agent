import unittest

from support_agent import data, texts
from support_agent.stats import GROUPS, METRICS, statistics
from tests import reference

AMOUNTS = ("total_sum", "refund_sum")


def cents(amount):
    return int(amount.replace(".", ""))


class StatsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dataset = data.load()

    def run_stat(self, metric, group_by="none"):
        return statistics(self.dataset, metric, group_by)

    def notes(self, result, kind):
        return [note.params for note in result.notes if note.kind == kind]

    def values(self, metric, group_by="none"):
        (note,) = self.notes(self.run_stat(metric, group_by), "stat_values")
        return {item["group"]: cents(item["value"]) if metric in AMOUNTS else item["value"]
                for item in note["values"]}

    def lines(self, result, lang):
        return "\n".join(texts.render(note, lang) for note in result.notes).split("\n")

    def test_all_metrics_and_groups_match_reference(self):
        for metric in METRICS:
            for group_by, column in GROUPS.items():
                with self.subTest(metric=metric, group_by=group_by):
                    values = self.values(metric, group_by)
                    self.assertEqual(values, reference.statistic(metric, column))
                    if column:
                        self.assertEqual(list(values), sorted(values))

    def test_global_values(self):
        self.assertEqual(self.values("order_count"), {None: 100})
        self.assertEqual(self.values("status_counts"), {None: {
            "Pending": 11, "Preparing": 10, "Out for Delivery": 9,
            "Delivered": 66, "Cancelled": 3}})
        self.assertEqual(self.values("total_sum"), {None: 1102909})
        self.assertEqual(self.values("refund_sum"), {None: 1990})

    def test_groups_add_up_to_the_global_value(self):
        for metric in ("order_count", *AMOUNTS):
            for group_by in ("restaurant", "channel", "city"):
                with self.subTest(metric=metric, group_by=group_by):
                    self.assertEqual(sum(self.values(metric, group_by).values()),
                                     self.values(metric)[None])
        for group_by in ("restaurant", "channel", "city"):
            with self.subTest(group_by=group_by):
                groups = self.values("status_counts", group_by).values()
                total = {s: sum(group[s] for group in groups) for s in data.STATUSES}
                self.assertEqual(total, self.values("status_counts")[None])

    def test_sums_include_every_status(self):
        rows = [r for r in reference.records() if r["order_id"] != "T10002"]
        self.assertEqual({r["payment_status"] for r in rows}, {"Paid", "Refunded", "Voided"})
        self.assertEqual(self.values("total_sum")[None],
                         sum(cents(r["order_total_usd"]) for r in rows))

    def test_exclusion_only_for_fields_used(self):
        expected = {"order_count": [], "status_counts": ["T10001"],
                    "total_sum": ["T10002"], "refund_sum": ["T10006"]}
        for metric, order_ids in expected.items():
            for group_by in GROUPS:
                with self.subTest(metric=metric, group_by=group_by):
                    found = self.notes(self.run_stat(metric, group_by), "excluded")
                    self.assertEqual([note["id"] for note in found], order_ids)

    def test_data_note_lists_merges_and_exclusions(self):
        merged = "T10007 在原始数据中有 2 行完全相同的记录，已合并为一个订单。"
        no_id = "其中没有订单号的记录：1 条（客户号 C00366）。"
        excluded = {
            "status_counts": "未计入 T10001：订单状态的记录值“Lost in Space”异常。",
            "total_sum": "未计入 T10002：订单总额的记录值“-12.00”异常。",
            "refund_sum": "未计入 T10006：退款金额的记录值“9999.99”异常。",
        }
        for metric in METRICS:
            for group_by in GROUPS:
                with self.subTest(metric=metric, group_by=group_by):
                    lines = self.lines(self.run_stat(metric, group_by), "zh")
                    self.assertIn(merged, lines)
                    self.assertIn(no_id, lines)
                    if metric in excluded:
                        self.assertIn(excluded[metric], lines)

    def test_cancelled_portion_per_group(self):
        for group_by, column in GROUPS.items():
            with self.subTest(group_by=group_by):
                result = self.run_stat("total_sum", group_by)
                found = {n["group"]: (n["count"], cents(n["amount"]))
                         for n in self.notes(result, "cancelled_in_sum")}
                self.assertEqual(found, reference.cancelled_totals(column))
                (unknown,) = self.notes(result, "unknown_status_in_sum")
                self.assertEqual(unknown["id"], "T10001")
        for metric in ("order_count", "status_counts", "refund_sum"):
            self.assertEqual(self.notes(self.run_stat(metric), "cancelled_in_sum"), [])

    def test_only_listed_metrics_exist(self):
        for metric in ("average_total", "late_count", "revenue", ""):
            with self.subTest(metric=metric):
                result = self.run_stat(metric)
                self.assertEqual(result.view["allowed"], list(METRICS))
                self.assertEqual(result.notes, [])
        result = self.run_stat("order_count", "customer")
        self.assertEqual(result.view["allowed"], ["none", "restaurant", "channel", "city"])

    def test_values_are_not_in_the_view(self):
        for metric in METRICS:
            for group_by in GROUPS:
                with self.subTest(metric=metric, group_by=group_by):
                    self.assertEqual(self.run_stat(metric, group_by).view,
                                     {"metric": metric, "group_by": group_by})

    def test_lines(self):
        total = self.run_stat("total_sum")
        self.assertEqual(self.lines(total, "zh")[0], "订单总额合计：$11,029.09")
        self.assertIn("合计中包含已取消订单 3 个，共 $234.45。", self.lines(total, "zh"))
        self.assertIn("Cancelled orders in this sum: 3, totalling $234.45.",
                      self.lines(total, "en"))
        self.assertEqual(
            self.lines(self.run_stat("status_counts"), "zh")[0],
            "各状态订单数：待处理 11，制作中 10，配送中 9，已送达 66，已取消 3")

        grouped = self.run_stat("total_sum", "restaurant")
        zh, en = self.lines(grouped, "zh"), self.lines(grouped, "en")
        self.assertEqual(zh[0], "订单总额合计（按门店）：")
        self.assertEqual(en[0], "Sum of order totals by restaurant:")
        self.assertTrue(zh[1].startswith("R001：$"))
        self.assertIn("门店 R004：合计中包含已取消订单 1 个，共 $46.55。", zh)
        self.assertIn("Restaurant R004: Cancelled orders in this sum: 1, totalling $46.55.", en)
        self.assertIn("门店 R004：合计中包含 T10001，其状态异常，无法知道是否已取消。", zh)


if __name__ == "__main__":
    unittest.main()
