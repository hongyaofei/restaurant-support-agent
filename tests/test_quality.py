import re
import unittest

from support_agent import data, texts
from support_agent.quality import list_issues
from tests import reference
from tests.test_data import DOCUMENTED_FLAGS
from tests.test_lookup import NOTES


class QualityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = list_issues(data.load())
        (cls.note,) = cls.result.notes

    def test_listing_is_exact(self):
        listed = {
            record["id"] or record["customer"]:
                {flag["field"]: (flag["raw"], flag["reason"]) for flag in record["flags"]}
            for record in self.note.params["flagged"]
        }
        self.assertEqual(listed, DOCUMENTED_FLAGS)
        self.assertEqual({key: set(flags) for key, flags in listed.items()}, reference.flags())
        self.assertEqual(self.note.params["merged"], [{"id": "T10007", "rows": 2}])

    def test_rendered_listing(self):
        headings = ("有异常或缺失的记录共 6 条：", "Records with unreliable or missing data: 6")
        for position, lang in enumerate(("zh", "en")):
            with self.subTest(lang=lang):
                heading, *sentences = texts.render(self.note, lang).split("\n")
                self.assertEqual(heading, headings[position])
                self.assertEqual(sorted(sentences), sorted(n[position] for n in NOTES.values()))
                self.assertEqual(sentences[-1], NOTES["T10007"][position])

    def test_fax_order_is_not_listed(self):
        self.assertNotIn("T10003", texts.render(self.note, "en"))

    def test_view_holds_counts_only(self):
        self.assertEqual(self.result.view, {"flagged_records": 6, "merged_orders": 1})
        self.assertIsNone(re.search(r"[TC]\d{5}", str(self.result.view)))


if __name__ == "__main__":
    unittest.main()
