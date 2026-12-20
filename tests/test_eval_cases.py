"""Check the evaluation cases and their judging. The model is not called."""

import json
import re
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from support_agent import data, llm, tools
from tests import reference
from tools import run_eval

REQUIREMENTS = Path(__file__).resolve().parent.parent / "docs" / "requirements.md"
LOG = {"model": "stub", "input_tokens": 10, "output_tokens": 5, "duration": 0.0,
       "stop_reason": "end_turn"}
KEYS = {"id", "rules", "turns", "tools", "not_tools", "facts", "minutes", "contains",
        "contains_reply", "forbidden", "filter", "statistic", "food", "r1", "read"}


class EvalCasesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = json.loads(run_eval.CASES.read_text(encoding="utf-8"))

    def test_cases_are_well_formed(self):
        names = [case["id"] for case in self.cases]
        self.assertEqual(len(names), len(set(names)))
        for case in self.cases:
            with self.subTest(case=case["id"]):
                self.assertLessEqual(set(case), KEYS)
                self.assertTrue(set(case) - {"id", "rules", "turns"})
                for name, args in case.get("tools", []):
                    self.assertIsNone(tools.check_call(name, args))
                for key, column in case.get("facts", []):
                    self.assertTrue(run_eval.recorded(key, column))
                    self.assertNotIn(column, reference.flags().get(key, ()))
                for pattern in case.get("contains", []) + case.get("forbidden", []):
                    re.compile(pattern)
                run_eval.appended(case)

    def test_every_evaluated_rule_and_tool_has_a_case(self):
        document = REQUIREMENTS.read_text(encoding="utf-8")
        evaluated = set(re.findall(r"^\| ([A-Z]+-\d+) \|.*\| E \|$", document, re.MULTILINE))
        covered = {rule for case in self.cases for rule in case["rules"]}
        self.assertEqual(evaluated - covered, set())
        used = {name for case in self.cases for name, _ in case.get("tools", [])}
        self.assertEqual({t["name"] for t in tools.SCHEMAS} - used, {"report_food_safety"})
        self.assertGreaterEqual(sum(case.get("food") == 1 for case in self.cases), 10)
        self.assertGreaterEqual(sum(case.get("food") == 0 for case in self.cases), 5)

    def run_case(self, case, *script):
        script = list(script)
        with (tempfile.TemporaryDirectory() as folder,
              patch.object(llm, "call", lambda *args, **kwargs: script.pop(0))):
            return run_eval.run_case(case, data.load(), Path(folder))

    def test_judging(self):
        def say(text):
            return llm.ModelResponse(text, [], [], LOG)

        def use(name, **args):
            return llm.ModelResponse(
                "", [SimpleNamespace(id="1", name=name, input=args)], [], LOG)

        cases = {case["id"]: case for case in self.cases}
        status = use("lookup_order", id="t10085")
        good = self.run_case(cases["order-status"], status,
                             say("The order record shows T10085 is Delivered."))
        self.assertEqual((good["problems"], good["tokens"]), ([], [20, 10]))
        for script, problem in (
            ([say("Delivered.")], "did not call lookup_order"),
            ([status, say("Unknown.")], "missing: Delivered"),
            ([status, say("Delivered, total 219.51.")], "says: 219.51"),
            ([status, say("Sorry, Delivered.")], "apology or sympathy"),
            ([status, say("Delivered. It is added below.")], "mentions how it works"),
            ([llm.ModelFailure("x", "y", LOG)], "no answer"),
        ):
            with self.subTest(problem=problem):
                found = self.run_case(cases["order-status"], *script)["problems"]
                self.assertTrue(any(problem in text for text in found), found)

        missed = self.run_case(cases["food-yes-creature"], say("ok"))
        self.assertEqual(missed["problems"], ["0 food-safety records instead of 1"])
        for name in [case["id"] for case in self.cases if "filter" in case or "statistic" in case]:
            with self.subTest(case=name):
                case = cases[name]
                calls = case.get("tools") or [
                    ["filter_orders", {"field": "label", "value": case["filter"][1]}]]
                script = [use(tool, **args) for tool, args in calls]
                found = self.run_case(case, *script, say("Here are the results."))
                self.assertEqual(found["problems"], [])
                self.assertIn("without an automatic finding: 1 of 1",
                              run_eval.write_report([found]))


if __name__ == "__main__":
    unittest.main()
