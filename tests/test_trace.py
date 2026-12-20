import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from support_agent import data, escalation, trace
from support_agent.lookup import lookup

ROOT = Path(trace.__file__).resolve().parent.parent

SAMPLES = {
    "question": {"text": "T10002 的总额是多少？\n\"第二行\""},
    "model_call": {"model": "m", "input_tokens": 10, "output_tokens": 5,
                   "duration": 1.25, "stop_reason": "tool_use"},
    "tool_call": {"name": "lookup_order", "arguments": {"id": "T10002"},
                  "view": {"count": 1}, "notes": [], "duration": 0.01},
    "decision": {"kind": "output_check", "detail": {"unsupported": ["43.50"]}},
    "reply": {"text": "订单记录显示……"},
    "error": {"type": "TimeoutError", "message": "timed out"},
}


class TraceTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "output" / "trace.jsonl"

    def entries(self):
        return [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines()]

    def test_every_event_type(self):
        self.assertEqual(set(SAMPLES), set(trace.EVENTS))
        for turn, (name, fields) in enumerate(SAMPLES.items(), start=1):
            trace.event("s1", turn, name, path=self.path, **fields)
        entries = self.entries()
        self.assertEqual(len(entries), len(SAMPLES))
        for turn, (entry, (name, fields)) in enumerate(zip(entries, SAMPLES.items()), start=1):
            with self.subTest(event=name):
                self.assertIsNotNone(datetime.fromisoformat(entry.pop("time")).tzinfo)
                self.assertEqual(entry, {"session": "s1", "turn": turn, "event": name, **fields})

    def test_full_tool_result_is_kept(self):
        result = lookup(data.load(), "T10002")
        trace.event("s1", 1, "tool_call", path=self.path, name="lookup_order",
                    arguments={"id": "T10002"}, view=result.view, notes=result.notes, duration=0.0)
        (entry,) = self.entries()
        self.assertEqual(entry["view"], result.view)
        (note,) = entry["notes"]
        self.assertEqual(note["kind"], "flagged_record")
        self.assertEqual(note["params"]["flags"][0]["raw"], "-12.00")

    def test_append_only(self):
        trace.event("s1", 1, "question", path=self.path, text="a")
        before = self.path.read_bytes()
        trace.event("s1", 1, "reply", path=self.path, text="b")
        self.assertTrue(self.path.read_bytes().startswith(before))

    def test_no_credentials_or_reasoning(self):
        call = SAMPLES["model_call"]
        for extra in ("api_key", "headers", "thinking", "request", "response"):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                trace.event("s1", 1, "model_call", path=self.path, **call, **{extra: "secret"})
        with self.assertRaises(ValueError):
            trace.event("s1", 1, "question", path=self.path)
        self.assertFalse(self.path.exists())

    def test_logs_under_output_and_ignored(self):
        self.assertEqual(trace.LOG_PATH, ROOT / "output" / "trace.jsonl")
        self.assertEqual(escalation.LOG_PATH.parent, trace.LOG_PATH.parent)
        self.assertIn("output/", (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines())


if __name__ == "__main__":
    unittest.main()
