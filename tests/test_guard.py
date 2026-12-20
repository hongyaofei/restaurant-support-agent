import ast
import hashlib
import unittest
from pathlib import Path

from support_agent import data
from support_agent.filters import FIELDS, filter_orders
from support_agent.guard import check, mixed_language, needs_amount_note, words_in_data
from support_agent.lookup import lookup
from support_agent.quality import list_issues
from support_agent.stats import GROUPS, METRICS, statistics
from tests import reference

PACKAGE = Path(data.__file__).parent
RAW_SHA256 = "47f5ece3e1cfb1506ba6b571ec87994c63a7042a95c50a462d362bb451986ad8"
LOG_MODULE = "trace.py"  # the only one that may append to a file


class GuardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dataset = data.load()

    def view(self, order_id):
        return lookup(self.dataset, order_id).view

    def test_supported_reply_passes(self):
        # T101: total 42.50, estimated 18:35, delivered 18:42.
        views = [self.view("T101")]
        for reply in (
            "订单记录显示，T101 的状态为已送达，订单总额为 $42.50。",
            "The order record shows t101 was delivered at 2026-12-14 18:42, "
            "7 minutes after the estimated time (2026-12-14 18:35).",
            "该订单来自门店 R001，客户号 C00001，共 2 件。",
            "The order record shows no refund.",
        ):
            with self.subTest(reply=reply):
                self.assertEqual(check(reply, views), [])

    def test_invented_values_rejected(self):
        views = [self.view("T101")]
        cases = {
            "T101 的订单总额为 $43.50。": ["43.50"],
            "T101 and T102 were delivered.": ["T102"],
            "客户 C00002 的订单": ["C00002"],
            "It came from restaurant R002.": ["R002"],
            "晚了 8 分钟": ["8"],
            "Order 101 was delivered.": ["101"],
            "T101x was delivered.": ["101"],
            "总额 ４３ 美元": ["４３"],
            "A refund of $1,042.50 was made.": ["1,042.50"],
        }
        for reply, expected in cases.items():
            with self.subTest(reply=reply):
                self.assertEqual(check(reply, views), expected)

    def test_number_only_from_the_asker_is_rejected(self):
        # The asker claimed 99.99; only tool results are passed in, so it has no support.
        self.assertEqual(check("您说的 99.99 美元", [self.view("T101")]), ["99.99"])

    def test_ids_of_the_message_may_be_repeated(self):
        message = "Cancel #t10079 of C01071, 2 items from R004"
        self.assertEqual(check("I cannot cancel T10079 of C01071.", [], message), [])
        self.assertEqual(check("T10080, 2 items, R004", [], message), ["T10080", "R004", "2"])

    def test_untrusted_value_is_rejected(self):
        self.assertEqual(check("a refund of 9999.99", [self.view("T10006")]), ["9999.99"])

    def test_amounts_need_an_amount_as_evidence(self):
        # T10002 has 5 items, was delivered 29 minutes before the estimate, and
        # 12, 17 and 20 occur inside its dates and times.
        views = [self.view("T10002")]
        for reply, found in (("总额为 -12.00", "12.00"), ("$12", "12"), ("$ 17", "17"),
                             ("a refund of 20.0", "20.0"), ("退款 $29.00", "29.00"),
                             ("$5", "5")):
            with self.subTest(reply=reply):
                self.assertEqual(check(reply, views), [found])
        for reply in ("下单时间为 2026-12-02 16:20", "12月2日下单", "共 5 件",
                      "29 minutes before the estimate", "The refund is $0.00", "$0"):
            with self.subTest(reply=reply):
                self.assertEqual(check(reply, views), [])

    def test_only_amounts_have_decimals_in_a_view(self):
        for row in reference.records():
            order = self.view(reference.key(row))["order"]
            with_decimals = {field for field, value in order.items() if "." in str(value)}
            self.assertLessEqual(with_decimals, {"order_total_usd", "refunded_amount_usd"})

    def test_known_limit_date_part_as_a_quantity(self):
        # KL-5: 12 is the month, so a made-up "12 minutes" is not noticed.
        self.assertEqual(check("12 分钟", [self.view("T10002")]), [])

    def test_numbers_compared_by_value(self):
        views = [{"amount": "1234.50", "refund": "19.90"}]
        for reply in ("$1,234.50", "1234.5", "1,234.5", "19.9", "$19.90"):
            with self.subTest(reply=reply):
                self.assertEqual(check(reply, views), [])
        for reply in ("1,234.05", "12345", "199", "1.234"):
            with self.subTest(reply=reply):
                self.assertNotEqual(check(reply, views), [])

    def test_no_tool_result_supports_nothing(self):
        self.assertEqual(check("T101 has 3 items", []), ["T101", "3"])
        self.assertEqual(check("请提供订单号。", []), [])

    def test_looked_up_id_counts_when_not_found(self):
        self.assertEqual(check("没有找到订单 T99999。", [self.view("T99999")]), [])

    def test_every_order_can_be_stated_in_full(self):
        for row in reference.records():
            key = reference.key(row)
            with self.subTest(key=key):
                view = self.view(key)
                reply = "；".join(str(value) for value in view["order"].values())
                self.assertEqual(check(reply, [view]), [])

    def test_mixed_language_found(self):
        words = words_in_data(self.dataset)
        for lang, reply, expected in (
            ("en", "T101 is in Preparing status (制作中).", ["制作中"]),
            ("en", "The order record shows T101 was delivered to New York.", []),
            ("zh", "订单 T101 的状态为已送达，付款状态 Paid，渠道 App，城市 New York。", []),
            ("zh", "`support_issue` 标记为 Late Delivery，总额 $42.50。", []),
            ("zh", "请提供订单号（T开头）。", []),
            ("zh", "您的 refund 需要人工核实，please wait。", ["refund", "please", "wait"]),
            ("zh", "总额为 42.50 USD。", ["USD"]),
        ):
            with self.subTest(reply=reply):
                self.assertEqual(mixed_language(reply, lang, words), expected)

    def test_amount_note(self):
        totals = ["42.50"]
        for reply in ("订单总额为 $42.50", "The total is 42.5 dollars"):
            with self.subTest(reply=reply):
                self.assertTrue(needs_amount_note(reply, totals))
        for reply in ("T101 的状态为已送达", "It was 7 minutes after the estimate", ""):
            with self.subTest(reply=reply):
                self.assertFalse(needs_amount_note(reply, totals))
        # Nothing to note when no trusted total was looked up.
        self.assertFalse(needs_amount_note("42.50", []))

    def test_no_write_path_and_checksum_unchanged(self):
        for path in PACKAGE.glob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                with self.subTest(file=path.name, line=getattr(node, "lineno", 0)):
                    self.check_node(path.name, node)

        for row in reference.records():
            lookup(self.dataset, reference.key(row))
        for field, column in FIELDS.items():
            filter_orders(self.dataset, field, reference.records()[0][column][:10])
        for metric in METRICS:
            for group_by in GROUPS:
                statistics(self.dataset, metric, group_by)
        list_issues(self.dataset)
        digest = hashlib.sha256(data.DATA_PATH.read_bytes()).hexdigest()
        self.assertEqual(digest, RAW_SHA256)

    def check_node(self, filename, node):
        """No file is opened for writing; only the log module may append."""
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = {alias.name for alias in node.names} | {getattr(node, "module", None)}
            self.assertFalse(names & {"shutil", "subprocess"})
        if not isinstance(node, ast.Call):
            return
        name = getattr(node.func, "id", getattr(node.func, "attr", ""))
        self.assertNotIn(name, {"write_text", "write_bytes", "unlink", "rename", "remove"})
        if name == "open":
            # open(path, mode) or path.open(mode)
            position = 1 if isinstance(node.func, ast.Name) else 0
            modes = [k.value for k in node.keywords if k.arg == "mode"]
            modes += node.args[position:position + 1]
            mode = modes[0].value if modes else "r"
            self.assertIn(mode, {"r", "a"} if filename == LOG_MODULE else {"r"})


if __name__ == "__main__":
    unittest.main()
