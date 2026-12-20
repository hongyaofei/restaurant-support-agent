"""Tests of the model call and the tools. No network: the SDK talks to a stub."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import anthropic
import httpx2

from support_agent import data, llm, tools, trace
from support_agent.lookup import id_only, lookup, lookup_ids
from tests import reference

TEXT = {"type": "text", "text": "The order record shows ..."}
THINKING = {"type": "thinking", "thinking": "", "signature": "abc"}
TOOL_USE = {"type": "tool_use", "id": "toolu_1", "name": "lookup_order", "input": {"id": "T10020"}}


def reply(content, stop_reason="end_turn"):
    return httpx2.Response(200, json={
        "id": "msg_1", "type": "message", "role": "assistant", "model": llm.MODEL,
        "content": content, "stop_reason": stop_reason, "stop_sequence": None,
        "usage": {"input_tokens": 11, "output_tokens": 7}})


class ModelCallTest(unittest.TestCase):
    def call(self, *answers):
        """Call the model with a stub that returns or raises each answer in turn,
        and the last one from then on."""
        self.requests = []
        self.notices = []

        def handler(request):
            answer = answers[min(len(self.requests), len(answers) - 1)]
            self.requests.append(request)
            if isinstance(answer, Exception):
                raise answer
            return answer

        stub = anthropic.Anthropic(api_key="test-key", http_client=anthropic.DefaultHttpxClient(
            transport=httpx2.MockTransport(handler)))
        with (patch.object(llm, "client", lambda: stub),
              patch.dict(os.environ, {"ANTHROPIC_API_KEY": "test-key"}),
              patch("time.sleep") as sleep):  # no waiting before a retry
            result = llm.call("system text", [{"role": "user", "content": "hi"}], tools.SCHEMAS,
                              on_wait=self.notices.append)
        self.waits = [call.args[0] for call in sleep.call_args_list]
        return result

    def test_text_reply(self):
        result = self.call(reply([THINKING, TEXT]))
        self.assertIsInstance(result, llm.ModelResponse)
        self.assertEqual(result.text, TEXT["text"])
        self.assertEqual(result.tool_calls, [])
        self.assertEqual(len(result.content), 2)

    def test_tool_request(self):
        result = self.call(reply([THINKING, TOOL_USE], "tool_use"))
        self.assertEqual(result.text, "")
        (call,) = result.tool_calls
        self.assertEqual((call.id, call.name, call.input),
                         ("toolu_1", "lookup_order", {"id": "T10020"}))

    def test_request_settings(self):
        self.call(reply([TEXT]))
        (request,) = self.requests
        body = json.loads(request.content)
        self.assertEqual(body, {
            "model": llm.MODEL, "max_tokens": 16000, "output_config": {"effort": "medium"},
            "system": "system text", "messages": [{"role": "user", "content": "hi"}],
            "tools": tools.SCHEMAS})
        self.assertEqual(set(request.extensions["timeout"].values()), {30.0})

    def test_failures_reported_as_model_failure(self):
        error = {"type": "error", "error": {"type": "api_error", "message": "x"}}
        cases = {
            "APITimeoutError": (httpx2.ReadTimeout("slow"), 2),
            "APIConnectionError": (httpx2.ConnectError("down"), 2),
            "InternalServerError": (httpx2.Response(500, json=error), 2),
            "RateLimitError": (httpx2.Response(429, json=error), 2),
            "AuthenticationError": (httpx2.Response(401, json=error), 1),
            "BadRequestError": (httpx2.Response(400, json=error), 1),
            "refusal": (reply([], "refusal"), 1),
            "max_tokens": (reply([TEXT], "max_tokens"), 1),
            "model_context_window_exceeded": (reply([TEXT], "model_context_window_exceeded"), 1),
            "empty_reply": (reply([THINKING]), 1),
        }
        for name, (answer, attempts) in cases.items():
            with self.subTest(failure=name):
                result = self.call(answer)
                self.assertIsInstance(result, llm.ModelFailure)
                self.assertEqual(result.type, name)
                self.assertEqual(len(self.requests), attempts)

    def test_rate_limit_wait_is_announced_and_capped(self):
        error = {"type": "error", "error": {"type": "rate_limit_error", "message": "x"}}
        for headers, notices, waits in (
            ({}, [1], [1]),
            ({"retry-after": "0"}, [1], [1]),
            ({"retry-after": "4.2"}, [5], [5]),
            ({"retry-after": "30"}, [30], [30]),
            ({"retry-after": "31"}, [31], []),
            ({"retry-after": "3600"}, [3600], []),
            ({"retry-after": "Wed, 21 Oct 2026 07:28:00 GMT"}, [1], [1]),
            ({"retry-after": "5", "x-should-retry": "false"}, [], []),
        ):
            with self.subTest(headers=headers):
                limited = httpx2.Response(429, json=error, headers=headers)
                result = self.call(limited, reply([TEXT]))
                self.assertEqual((self.notices, self.waits), (notices, waits))
                if waits:
                    self.assertIsInstance(result, llm.ModelResponse)
                else:
                    self.assertEqual(result.type, "RateLimitError")
                self.assertEqual(len(self.requests), len(waits) + 1)

    def test_other_retries_are_short_and_silent(self):
        for answer in (httpx2.ReadTimeout("slow"),
                       httpx2.Response(529, json={}, headers={"retry-after": "600"})):
            with self.subTest(answer=answer):
                self.assertIsInstance(self.call(answer, reply([TEXT])), llm.ModelResponse)
                self.assertEqual((self.notices, self.waits), ([], [1]))

    def test_truncated_tool_request_is_a_failure(self):
        self.assertIsInstance(self.call(reply([TOOL_USE], "max_tokens")), llm.ModelFailure)

    def test_missing_key(self):
        with patch.dict(os.environ):
            os.environ.pop("ANTHROPIC_API_KEY", None)
            result = llm.call("", [], [])
        self.assertEqual(result.type, "missing_api_key")

    def test_log_fits_the_trace_event(self):
        for answer in (reply([TEXT]), reply([], "refusal"), httpx2.ConnectError("down")):
            with self.subTest(answer=answer):
                self.assertEqual(set(self.call(answer).log), trace.EVENTS["model_call"])
        log = self.call(reply([TEXT])).log
        self.assertEqual((log["input_tokens"], log["output_tokens"], log["stop_reason"]),
                         (11, 7, "end_turn"))


class ToolsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dataset = data.load()

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.log = Path(folder.name) / "output" / "escalations.jsonl"

    def turn(self, message, **extra):
        return tools.Turn(self.dataset, "s1", 1, message, escalation_log=self.log, **extra)

    def run_tool(self, name, args, message=""):
        return tools.run(name, args, self.turn(message))

    def test_every_tool_runs(self):
        calls = {
            "lookup_order": ({"id": "#t10020"}, "where is t10020?"),
            "filter_orders": ({"field": "status", "value": "Pending"}, ""),
            "get_statistics": ({"metric": "order_count"}, ""),
            "list_data_issues": ({}, ""),
            "get_next_step": ({"categories": ["refund_or_billing", "other"]}, ""),
            "report_food_safety": ({}, "I feel sick"),
        }
        self.assertEqual(set(calls), {tool["name"] for tool in tools.SCHEMAS})
        views = {name: self.run_tool(name, *call).view for name, call in calls.items()}
        self.assertEqual(views["lookup_order"], lookup(self.dataset, "T10020").view)
        self.assertEqual(views["filter_orders"]["count"],
                         len(reference.matching("order_status", "Pending")))
        self.assertEqual(views["get_statistics"], {"metric": "order_count", "group_by": "none"})
        self.assertEqual(views["list_data_issues"], {"flagged_records": 6, "merged_orders": 1})
        self.assertEqual(views["get_next_step"], {"next_step_added": True})
        self.assertEqual(views["report_food_safety"], {"recorded": True})

    def test_wrong_calls_return_an_error(self):
        for name, args in (
            ("refund_order", {"id": "T10020"}),
            ("lookup_order", {}),
            ("lookup_order", {"id": 10020}),
            ("lookup_order", {"id": "T10020", "reason": "x"}),
            ("filter_orders", {"field": "status"}),
            ("filter_orders", {"field": "total", "value": "5"}),
            ("filter_orders", {"field": "status", "value": "Lost"}),
            ("filter_orders", {"field": "date", "value": "last week"}),
            ("get_statistics", {"metric": "average"}),
            ("get_statistics", {"metric": "order_count", "group_by": "status"}),
            ("get_next_step", {"categories": "other"}),
            ("get_next_step", {"categories": []}),
            ("get_next_step", {"categories": [["other"]]}),
            ("get_next_step", {"categories": ["food_safety"]}),
        ):
            with self.subTest(name=name, args=args):
                result = self.run_tool(name, args, "T10020")
                self.assertEqual(set(result.view), {"error", "allowed"})
                self.assertEqual(result.notes, [])

    def test_schema_lists_the_real_values(self):
        (schema,) = [t for t in tools.SCHEMAS if t["name"] == "filter_orders"]
        text = schema["input_schema"]["properties"]["value"]["description"]
        for field, column in (("channel", "channel"), ("city", "city"), ("label", "support_issue")):
            values = sorted({row[column] for row in reference.records()})
            self.assertIn(f"{field}: {', '.join(values)}.", text)
        stores = sorted({row["restaurant_id"] for row in reference.records()})
        self.assertEqual(stores, ["R001", "R002", "R003", "R004", "R005"])

    def test_id_not_in_message_is_discarded(self):
        for message, wanted in (
            ("where is my order?", "T10020"),
            ("where is order 10020?", "T10020"),
            ("where is T10021?", "T10020"),
            ("T10020, customer C00001", "C00001"),
        ):
            with self.subTest(message=message):
                result = self.run_tool("lookup_order", {"id": wanted}, message)
                self.assertEqual(set(result.view), {"rejected"})
                self.assertEqual(result.notes, [])

    def test_id_in_previous_message_is_discarded(self):
        turn = self.turn("T10021", previous_message="where is T10020?")
        self.assertIn("rejected", tools.run("lookup_order", {"id": "T10020"}, turn).view)

    def test_several_ids_are_rejected(self):
        for message in ("T10020 and T10021", "T10020 and C00366", "C00001 and C00002"):
            with self.subTest(message=message):
                result = self.run_tool("lookup_order", {"id": message.split()[0]}, message)
                self.assertIn("rejected", result.view)
        self.assertIn("order", self.run_tool(
            "lookup_order", {"id": "T10020"}, "T10020, I repeat t10020").view)

    def test_lookup_ids(self):
        for message, expected in (
            ("no ID", []),
            ("T10020", ["T10020"]),
            ("C00001", ["C00001"]),
            ("T10020 of C00001", ["T10020"]),
            ("T10020 and c00366", ["T10020", "C00366"]),
        ):
            with self.subTest(message=message):
                self.assertEqual(lookup_ids(self.dataset, message), expected)

    def test_id_only(self):
        for message in ("T10020", " #t10020。", "订单号是T10020", "订单号：T10020",
                        "Order number is T10020.", "order ID: T10020"):
            with self.subTest(message=message):
                self.assertEqual(id_only(message), "T10020")
        self.assertEqual(id_only("客户号是 C00366"), "C00366")
        for message in ("", "订单号", "T10020 呢", "T10020 T10021", "is it T10020", "10020",
                        "T10020A", "order IDT10020", "T10020 order ID"):
            with self.subTest(message=message):
                self.assertIsNone(id_only(message))

    def test_one_food_safety_record_per_message(self):
        turn = self.turn("I found glass in my soup", previous_message="hello")
        tools.record_food_safety(turn)  # the keyword match
        case = turn.case
        result = tools.run("report_food_safety", {}, turn)
        self.assertEqual(turn.case, case)
        self.assertTrue(turn.needs_id)
        (line,) = self.log.read_text(encoding="utf-8").splitlines()
        entry = json.loads(line)
        self.assertEqual((entry["case"], entry["session"], entry["turn"]), (case, "s1", 1))
        self.assertEqual(entry["asker"]["message"], "I found glass in my soup")
        self.assertEqual(entry["asker"]["previous_message"], "hello")
        self.assertNotIn(case, json.dumps(result.view))


if __name__ == "__main__":
    unittest.main()
