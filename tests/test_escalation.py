import json
import tempfile
import unittest
from pathlib import Path

from support_agent import data, escalation
from support_agent.lookup import extract_ids
from tests import reference

SHOULD_MATCH = {
    "symptoms": ["吃完以后拉肚子", "孩子一直呕吐", "I got food poisoning", "My son threw up"],
    "allergy": ["我对花生过敏，吃完起疹子", "She had an allergic reaction"],
    "foreign object": ["汤里有一根头发", "沙拉里有虫子", "There was glass in my soup",
                       "I found a hair in it"],
    "contamination": ["面包发霉了", "The bread was moldy", "The food was contaminated"],
    "spoilage": ["牛奶变质了", "肉是馊的", "The chicken was rotten", "It smelled bad"],
    "undercooked": ["鸡肉没熟", "鸡肉没煮熟", "里面还是生的", "The chicken was raw",
                    "The burger wasn't fully cooked", "The burger wasn’t cooked"],
}
SHOULD_NOT_MATCH = [
    "T10001 到了吗", "我要退款", "菜凉了", "味道很差", "送晚了一个小时", "少送了一份薯条",
    "发生的事情我不熟悉", "support_issue 是 Food Quality 的订单有哪些",
    "Where is my order?", "The food was cold", "I'll check the bill", "It arrived late",
    "How many orders were cancelled?", "I was still waiting",
]


class EscalationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dataset = data.load()
        cls.rows = {reference.key(row): row for row in reference.records()}

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "output" / "escalations.jsonl"

    def record(self, message, **extra):
        return escalation.record(self.dataset, message, "s1", 1, path=self.path, **extra)

    def supplement(self, case, message):
        escalation.supplement(self.dataset, case, message, "s1", 2, path=self.path)

    def entries(self):
        return [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines()]

    def test_keyword_match_in_every_category(self):
        self.assertEqual(set(SHOULD_MATCH), set(escalation.KEYWORDS_ZH))
        self.assertEqual(set(SHOULD_MATCH), set(escalation.KEYWORDS_EN))
        for category, messages in SHOULD_MATCH.items():
            for message in messages:
                with self.subTest(category=category, message=message):
                    self.assertIsNotNone(escalation.keyword_match(message))
        for message in SHOULD_NOT_MATCH:
            with self.subTest(message=message):
                self.assertIsNone(escalation.keyword_match(message))

    def test_label_values_never_match(self):
        for label in {row["support_issue"] for row in self.rows.values()}:
            with self.subTest(label=label):
                self.assertIsNone(escalation.keyword_match(label))

    def test_record_content_and_append_only(self):
        message = "T10005 吃完拉肚子 \"真的\"\n第二行"
        case, needs_id = self.record(message, previous_message="上一条")
        self.assertRegex(case, r"^CASE-[0-9a-f]{8}$")
        self.assertFalse(needs_id)
        (entry,) = self.entries()
        self.assertEqual((entry["type"], entry["case"]), ("record", case))
        self.assertEqual((entry["session"], entry["turn"]), ("s1", 1))
        self.assertTrue(entry["time"])
        self.assertEqual(entry["asker"], {
            "message": message, "previous_message": "上一条",
            "order_id": "T10005", "customer_id": None})

        before = self.path.read_bytes()
        self.supplement(case, "T10001")
        self.record("还是不舒服")
        after = self.path.read_bytes()
        self.assertTrue(after.startswith(before))
        self.assertEqual(len(self.entries()), 3)

    def test_facts_kept_apart_from_statements(self):
        self.record("T10002 的汤里有头发")
        (entry,) = self.entries()
        self.assertEqual(entry["data"], {
            "values": self.rows["T10002"], "flags": {"order_total_usd": "negative_total"}})
        self.assertNotIn("values", entry["asker"])

    def test_order_id_not_in_the_data(self):
        _, needs_id = self.record("T99999 made me sick")
        (entry,) = self.entries()
        self.assertEqual(entry["asker"]["order_id"], "T99999")
        self.assertEqual(entry["data"], "provided by the asker, not found in the data")
        self.assertFalse(needs_id)

    def test_customer_id_only(self):
        cases = [
            # message, facts of which record, is an ID still needed
            ("C00366 吃完呕吐", "C00366", False),
            ("C02023 吃完呕吐", "T10001", False),
            ("C02715 吃完呕吐", None, True),   # two orders
            ("C99999 吃完呕吐", None, True),   # not in the data
        ]
        for message, key, expected in cases:
            with self.subTest(message=message):
                _, needs_id = self.record(message)
                entry = self.entries()[-1]
                self.assertIsNone(entry["asker"]["order_id"])
                self.assertEqual(entry["asker"]["customer_id"], message[:6])
                if key:
                    self.assertEqual(entry["data"]["values"], self.rows[key])
                else:
                    self.assertNotIsInstance(entry["data"], dict)
                self.assertEqual(needs_id, expected)
        self.assertIsNone(self.entries()[2]["data"])
        self.assertEqual(self.entries()[3]["data"], escalation.NOT_FOUND)

    def test_two_orders_recorded_without_an_order_id(self):
        _, needs_id = self.record("T10001 和 T10002 都让我不舒服")
        (entry,) = self.entries()
        self.assertIsNone(entry["asker"]["order_id"])
        self.assertIsNone(entry["data"])
        self.assertTrue(needs_id)

    def test_no_id(self):
        _, needs_id = self.record("吃完不舒服")
        self.assertTrue(needs_id)
        self.assertIsNone(self.entries()[0]["data"])

    def test_supplement_adds_an_id(self):
        case, _ = self.record("吃完不舒服")
        for message, order_id, customer_id, key in (
                ("T10001", "T10001", None, "T10001"),
                ("客户号 C00366", None, "C00366", "C00366"),
                ("C02715", None, "C02715", None)):
            with self.subTest(message=message):
                self.supplement(case, message)
                entry = self.entries()[-1]
                self.assertEqual((entry["type"], entry["case"]), ("supplement", case))
                self.assertEqual(entry["asker"], {
                    "message": message, "order_id": order_id, "customer_id": customer_id})
                self.assertEqual(entry["data"] and entry["data"]["values"],
                                 self.rows[key] if key else None)

    def test_two_messages_two_records(self):
        first, _ = self.record("T10001 吃完不舒服")
        second, _ = self.record("T10001 吃完不舒服")
        self.assertNotEqual(first, second)
        self.assertEqual([entry["type"] for entry in self.entries()], ["record", "record"])

    def test_default_log_is_under_output(self):
        root = Path(escalation.__file__).resolve().parent.parent
        self.assertEqual(escalation.LOG_PATH, root / "output" / "escalations.jsonl")

    def test_extract_ids(self):
        cases = {
            "T10001 到了吗": (["T10001"], []),
            "订单#t10001，还有T10002。": (["T10001", "T10002"], []),
            "T10001 T10001": (["T10001"], []),
            "c00366的T103": (["T103"], ["C00366"]),
            "XT10001 T10001x 10001": ([], []),
            "R001 门店": ([], []),
        }
        for message, expected in cases.items():
            with self.subTest(message=message):
                self.assertEqual(extract_ids(message), expected)


if __name__ == "__main__":
    unittest.main()
