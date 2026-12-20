import unittest
from itertools import permutations
from unittest.mock import patch

from support_agent import texts
from support_agent.advice import CATEGORIES, next_steps

# R-7, in table order.
SENTENCES = {
    "refund_or_billing": (
        "这个问题需要人工核实处理。本系统无法办理退款，也不能修改订单。",
        "This needs to be checked by a staff member. "
        "This system cannot issue refunds or change orders."),
    "missing_or_wrong_item": (
        "订单数据里没有菜品清单，无法在这里核对菜品，需要人工核实。",
        "The order data has no item list, so the items cannot be checked here. "
        "A staff member needs to verify this."),
    "not_received_or_late": (
        "实际配送情况需要人工核实。",
        "What happened with the delivery needs to be checked by a staff member."),
    "food_quality": (
        "食品质量问题需要人工核实处理。",
        "A food quality concern needs to be checked by a staff member."),
    "other": (
        "这个问题需要人工核实处理。",
        "This needs to be checked by a staff member."),
}


def sentences(categories, lang):
    return [texts.render(note, lang) for note in next_steps(categories).notes]


class AdviceTest(unittest.TestCase):
    def test_every_category_has_its_sentence(self):
        self.assertEqual(list(CATEGORIES), list(SENTENCES))
        for category, expected in SENTENCES.items():
            with self.subTest(category=category):
                self.assertEqual(sentences([category], "zh"), [expected[0]])
                self.assertEqual(sentences([category], "en"), [expected[1]])
                self.assertEqual(next_steps([category]).view, {"next_step_added": True})

    def test_sentences_once_in_table_order(self):
        everything = [text for text, _ in SENTENCES.values()]
        for order in permutations(CATEGORIES):
            self.assertEqual(sentences([*order, order[0]], "zh"), everything)
        self.assertEqual(sentences(["food_quality", "refund_or_billing", "food_quality"], "en"),
                         [SENTENCES["refund_or_billing"][1], SENTENCES["food_quality"][1]])

    def test_unknown_category(self):
        for categories in (["food_safety"], ["other", "late"], [""]):
            with self.subTest(categories=categories):
                result = next_steps(categories)
                self.assertEqual(result.view["allowed"], list(CATEGORIES))
                self.assertEqual(result.notes, [])

    def test_no_category_adds_nothing(self):
        self.assertEqual(next_steps([]).notes, [])

    def test_no_record_written(self):
        with patch("builtins.open", side_effect=AssertionError("a file was opened")):
            for lang in ("zh", "en"):
                for text in sentences(list(CATEGORIES), lang):
                    self.assertNotIn("CASE", text)


if __name__ == "__main__":
    unittest.main()
