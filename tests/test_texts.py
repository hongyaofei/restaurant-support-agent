import unittest
from pathlib import Path

from support_agent import texts

REQUIREMENTS = Path(__file__).resolve().parent.parent / "docs" / "requirements.md"


class TextsTest(unittest.TestCase):
    def test_language_of_fixed_text(self):
        cases = [
            ("订单 T10001 到了吗", None, "zh"),
            ("T10001 退款", "en", "zh"),
            ("订单号 T10001", "en", "zh"),
            ("Where is T10001?", "zh", "en"),
            ("order ID T10001", "zh", "en"),
            ("T10001", "zh", "zh"),
            (" #t10001。", "zh", "zh"),
            ("C00366", "zh", "zh"),
            ("T10001", "en", "en"),
            ("T10001", None, "en"),
            ("12345", "zh", "en"),
            ("", "zh", "en"),
        ]
        for message, previous, expected in cases:
            with self.subTest(message=message, previous=previous):
                self.assertEqual(texts.language(message, previous), expected)

    def test_wording_is_the_one_in_the_requirements(self):
        document = REQUIREMENTS.read_text(encoding="utf-8")
        for group in (texts.FLAG_TEXTS, texts.NOTE_TEXTS, texts.NEXT_STEPS, texts.REPLIES):
            for name, versions in group.items():
                with self.subTest(name=name):
                    self.assertIn(f"| {versions['zh']} | {versions['en']} |", document)
        heading = texts.NOTES_HEADING
        self.assertIn(f'{heading["zh"]} / "{heading["en"]}"', document)

    def test_field_names_are_the_ones_in_the_requirements(self):
        document = REQUIREMENTS.read_text(encoding="utf-8")
        for name, versions in (texts.FIELD_NAMES | texts.METRIC_NAMES).items():
            with self.subTest(name=name):
                self.assertIn(f"{versions['zh']} / {versions['en']}", document)
        for status, chinese in texts.STATUS_NAMES_ZH.items():
            with self.subTest(status=status):
                self.assertIn(f"{status} {chinese}", document)


if __name__ == "__main__":
    unittest.main()
