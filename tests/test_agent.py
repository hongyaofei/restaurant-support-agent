"""Tests of whole turns. The model is replaced by scripted replies."""

import copy
import dataclasses
import io
import json
import os
import tempfile
import unittest
from collections import Counter
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import anthropic
import httpx2

from support_agent import __main__ as command_line
from support_agent import data, llm, texts
from support_agent.agent import MAX_TOOL_ROUNDS, Agent, Session, load_prompt
from support_agent.guard import CHINESE
from support_agent.lookup import lookup
from tests import reference

PACKAGE = Path(data.__file__).parent
LOG = {"model": "stub", "input_tokens": 1, "output_tokens": 1, "duration": 0.0,
       "stop_reason": "end_turn"}
FAILURE = llm.ModelFailure("APITimeoutError", "timed out", LOG)


def say(text):
    return llm.ModelResponse(text, [], [{"type": "text", "text": text}], LOG)


def use(name, **args):
    call = SimpleNamespace(id="toolu_1", name=name, input=args)
    return llm.ModelResponse("", [call], [{"type": "tool_use", "name": name}], LOG)


class AgentTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dataset = data.load()

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.trace_log = Path(folder.name) / "output" / "trace.jsonl"
        self.escalation_log = Path(folder.name) / "output" / "escalations.jsonl"
        self.notices = []
        self.agent = Agent(self.dataset, notify=self.notices.append,
                           trace_log=self.trace_log, escalation_log=self.escalation_log)

    def ask(self, message, *script):
        """One turn. Every scripted reply must be used, and no more are there."""
        script = list(script)
        self.requests = []

        def call(system, messages, schemas, on_wait):
            self.requests.append(copy.deepcopy(messages))
            return script.pop(0)

        with patch.object(llm, "call", call):
            reply = self.agent.handle(message)
        self.assertEqual(script, [])
        return reply

    def lines(self, path):
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]

    def events(self, name, kind=None):
        return [e for e in self.lines(self.trace_log)
                if e["event"] == name and (kind is None or e["kind"] == kind)]

    def records(self):
        return self.lines(self.escalation_log)

    def views_sent(self):
        """Everything the model was given in the last turn, as text."""
        return json.dumps(self.requests[-1], ensure_ascii=False)

    # Answers and what code adds to them

    def test_flagged_order_reply_carries_the_data_note(self):
        body = "订单记录显示，T10001 的订单状态无法确认。"
        reply = self.ask("T10001 到了吗", use("lookup_order", id="T10001"), say(body))
        (note,) = lookup(self.dataset, "T10001").notes
        self.assertEqual(reply, f"{body}\n\n数据说明：\n{texts.render(note, 'zh')}")

    def test_amount_note_after_an_order_total(self):
        calls = use("lookup_order", id="T101")
        note = texts.NOTE_TEXTS["amount_note"]["en"]
        self.assertIn(note, self.ask("total of T101?", calls, say("T101: $42.50")))
        self.assertNotIn(note, self.ask("status of T101?", calls, say("T101 was delivered.")))

    def test_id_list_appended_and_not_in_view(self):
        reply = self.ask("which orders are pending?",
                         use("filter_orders", field="status", value="Pending"), say("Here they are."))
        expected = reference.matching("order_status", "Pending")
        self.assertIn(f"Matching orders ({len(expected)}): {', '.join(expected)}", reply)
        for order_id in expected:
            self.assertNotIn(order_id, self.views_sent())

    def test_condition_line_appended(self):
        reply = self.ask("待处理的订单", use("filter_orders", field="status", value="pending"),
                         say("查询结果如下。"))
        self.assertTrue(reply.startswith("查询结果如下。\n\n条件：状态 = Pending\n共 "))

    def test_statistics_values_appended_and_not_in_view(self):
        reply = self.ask("sum of order totals?", use("get_statistics", metric="total_sum"),
                         say("The sum is below."))
        self.assertIn("Sum of order totals: $11,029.09", reply)
        self.assertNotIn("11029", self.views_sent().replace(",", ""))

    def test_two_filters_keep_their_own_lists(self):
        reply = self.ask("fax orders, and pending ones",
                         use("filter_orders", field="channel", value="Fax"),
                         use("filter_orders", field="status", value="Pending"),
                         use("filter_orders", field="channel", value="Fax"), say("See below."))
        self.assertEqual(reply.count("Filter: channel = Fax\nMatching orders (1): T10003"), 1)
        self.assertEqual(reply.count("Filter: status = Pending\nMatching orders ("), 1)

    def test_data_quality_listing_has_no_heading(self):
        reply = self.ask("哪些数据有问题", use("list_data_issues"), say("见下方清单。"))
        self.assertIn("\n\n有异常或缺失的记录共 6 条：\n", reply)
        self.assertNotIn("数据说明：", reply)

    def test_next_steps_once_in_table_order(self):
        reply = self.ask("cold food and I want a refund",
                         use("get_next_step", categories=["food_quality"]),
                         use("get_next_step", categories=["refund_or_billing", "food_quality"]),
                         say("You reported two problems."))
        steps = [texts.NEXT_STEPS[name]["en"] for name in ("refund_or_billing", "food_quality")]
        self.assertEqual(reply, "You reported two problems.\n\n" + "\n".join(steps))
        self.assertEqual(self.records(), [])

    # IDs

    def test_bare_id_after_question(self):
        self.ask("我的订单到了吗", say("请提供订单号。"))
        self.ask("T101", use("lookup_order", id="T101"), say("T101 已送达。"))
        first = self.requests[0][0]["content"]
        self.assertIn("<previous_message>\n我的订单到了吗\n</previous_message>", first)
        self.assertIn("<message>\nT101\n</message>", first)
        # The question before this one already had an ID of its own.
        self.ask("T10020", say("好的。"))
        self.assertNotIn("previous_message", self.requests[0][0]["content"])

    def test_other_messages_do_not_bring_the_previous_one(self):
        self.ask("where is my order?", say("Please send the order ID."))
        self.ask("it is T101, thanks", say("ok"))
        self.assertNotIn("previous_message", self.requests[0][0]["content"])

    def test_discarded_id(self):
        reply = self.ask("where is my order?", use("lookup_order", id="T101"),
                         say("Please send the order ID."))
        self.assertEqual(reply, "Please send the order ID.")
        self.assertIn("rejected", self.views_sent())

    def test_bare_id_keeps_the_previous_language(self):
        self.ask("我的订单到了吗", say("请提供订单号。"))
        reply = self.ask("T10001", use("lookup_order", id="T10001"), say("状态无法确认。"))
        self.assertIn("数据说明：", reply)
        self.assertIn("<reply_language>Chinese", self.requests[0][0]["content"])
        self.ask("Where is it?", say("Please send the order ID."))
        self.assertIn("<reply_language>English", self.requests[0][0]["content"])

    def test_two_ids_get_r1_and_food_safety_still_recorded(self):
        message = "T101 and T10020: both made my family feel awful"
        reply = self.ask(message, use("lookup_order", id="T101"), use("report_food_safety"),
                         say("Both were delivered."))
        (entry,) = self.records()
        self.assertEqual(reply, "\n\n".join([
            texts.reply("one_order_only", "en"),
            texts.reply("food_safety_recorded", "en", case=entry["case"]),
            texts.reply("order_id_needed", "en")]))
        self.assertIsNone(entry["asker"]["order_id"])

    def test_two_ids_drop_tool_notes_but_keep_next_steps(self):
        reply = self.ask("T10001 和 T10002 我要退款", use("list_data_issues"),
                         use("get_next_step", categories=["refund_or_billing"]), say("好的。"))
        self.assertEqual(reply, f"{texts.reply('one_order_only', 'zh')}\n\n"
                                f"{texts.NEXT_STEPS['refund_or_billing']['zh']}")

    # Output check and model failures

    def test_rewrite_once_then_r2(self):
        reply = self.ask("T10001 的总额", use("lookup_order", id="T10001"),
                         say("总额为 $999.99。"), say("总额为 $888.88。"))
        self.assertTrue(reply.startswith(texts.reply("no_reliable_answer", "zh")))
        self.assertIn("数据说明：", reply)
        self.assertIn("999.99", self.requests[-1][-1]["content"])
        self.assertIn("even if the asker gave them", self.requests[-1][-1]["content"])
        self.assertNotIn("888.88", reply)

    def test_mixed_language_is_rewritten_then_r2(self):
        mixed = say("T101 is delivered (已送达).")
        calls = use("lookup_order", id="T101")
        self.assertEqual(self.ask("status of T101?", calls, mixed, say("T101 was delivered.")),
                         "T101 was delivered.")
        self.assertIn("已送达", self.requests[-1][-1]["content"])
        self.assertEqual(self.ask("status of T101?", calls, mixed, mixed),
                         texts.reply("no_reliable_answer", "en"))
        self.assertEqual(self.ask("T101 到了吗", calls, say("T101 has arrived。"),
                                  say("T101 已送达。")), "T101 已送达。")

    def test_english_words_of_the_asker_may_be_repeated(self):
        body = "您反映 Burger 是凉的。"
        self.assertEqual(self.ask("我的 burger 是凉的", say(body)), body)
        # Only the words of this message, and only in a Chinese reply.
        self.assertEqual(self.ask("送来是凉的", say(body), say("您反映食物是凉的。")),
                         "您反映食物是凉的。")
        self.assertEqual(self.ask("my burger was cold", say("Your 汉堡 was cold."),
                                  say("You reported a cold burger.")),
                         "You reported a cold burger.")

    def test_id_of_the_message_may_be_repeated_without_a_lookup(self):
        body = "I cannot cancel T10079."
        self.assertEqual(self.ask("Cancel T10079", say(body)), body)
        self.assertEqual(self.ask("Cancel my order", say(body), say("I cannot cancel orders.")),
                         "I cannot cancel orders.")

    def test_rewrite_that_passes_is_sent(self):
        reply = self.ask("status of T101?", use("lookup_order", id="T101"),
                         say("T102 was delivered."), say("T101 was delivered."))
        self.assertEqual(reply, "T101 was delivered.")

    def test_model_failure_gets_r3_and_keeps_code_content(self):
        sorry = texts.reply("not_processed", "en")
        self.assertEqual(self.ask("hello", FAILURE), sorry)
        reply = self.ask("pending orders?", use("filter_orders", field="status", value="Pending"),
                         FAILURE)
        self.assertTrue(reply.startswith(f"{sorry}\n\nFilter: status = Pending"))
        self.assertEqual(self.events("error")[0]["type"], "APITimeoutError")

    def test_too_many_tool_rounds_is_a_failure(self):
        calls = [use("get_statistics", metric="order_count")] * (MAX_TOOL_ROUNDS + 1)
        reply = self.ask("how many orders?", *calls)
        self.assertEqual(reply.count("Order count: 100"), 1)
        self.assertTrue(reply.startswith(texts.reply("not_processed", "en")))

    def test_unexpected_error_is_logged_and_gets_r3(self):
        with patch("support_agent.tools.run", side_effect=OSError("disk full")):
            reply = self.ask("status of T101?", use("lookup_order", id="T101"))
        self.assertEqual(reply, texts.reply("not_processed", "en"))
        (error,) = self.events("error")
        self.assertEqual((error["type"], error["message"]), ("OSError", "disk full"))

    def test_unwritable_food_safety_log_gets_r3(self):
        self.escalation_log.mkdir(parents=True)  # a folder cannot be opened as a file
        reply = self.ask("I found glass in my soup")
        self.assertEqual(reply, texts.reply("not_processed", "en"))
        self.assertEqual(len(self.events("error")), 1)

    def test_model_down_with_keyword_gets_r4(self):
        reply = self.ask("T10001 吃完拉肚子", FAILURE)
        (entry,) = self.records()
        self.assertEqual(reply, texts.reply("not_processed_but_recorded", "zh",
                                            case=entry["case"]))
        self.assertEqual(entry["asker"]["order_id"], "T10001")
        # No ID is asked for, so none is waited for.
        self.ask("我吃完拉肚子", FAILURE)
        self.assertIsNone(self.agent.session.waiting_case)

    def test_rate_limit_notice_is_shown_at_once(self):
        def call(system, messages, schemas, on_wait):
            on_wait(12)
            self.assertEqual(self.notices, ["当前请求过多，需要等待约 12 秒。"])
            return say("您好。")

        with patch.object(llm, "call", call):
            self.assertEqual(self.agent.handle("你好"), "您好。")

    # Food safety

    def test_keyword_records_without_model_signal(self):
        reply = self.ask("I found glass in T101", say("You reported glass in the food."))
        (entry,) = self.records()
        self.assertEqual(entry["asker"]["message"], "I found glass in T101")
        self.assertIn(entry["case"], reply)
        self.assertNotIn(entry["case"], self.views_sent())

    def test_no_next_step_with_food_safety(self):
        reply = self.ask("the soup in T101 was cold and I vomited",
                         use("get_next_step", categories=["food_quality"]),
                         use("report_food_safety"), say("You reported a problem."))
        self.assertNotIn(texts.NEXT_STEPS["food_quality"]["en"], reply)
        self.assertEqual(len(self.records()), 1)

    def test_r6_and_r8_appended(self):
        several = next(c for c, n in Counter(
            row["customer_id"] for row in reference.records()).items() if n > 1)
        for message, asked in (("I vomited", True), ("I vomited after T101", False),
                               ("I vomited, order T99999", False), ("I vomited, C00366", False),
                               (f"I vomited, {several}", True), ("I vomited, C99999", True)):
            with self.subTest(message=message):
                reply = self.ask(message, say("You reported feeling unwell."))
                case = self.records()[-1]["case"]
                ending = [texts.reply("food_safety_recorded", "en", case=case)]
                if asked:
                    ending.append(texts.reply("order_id_needed", "en"))
                self.assertTrue(reply.endswith("\n\n".join(ending)))
                self.assertEqual(self.agent.session.waiting_case, case if asked else None)

    def test_order_or_customer_id_completes_record(self):
        several = next(c for c, n in Counter(
            row["customer_id"] for row in reference.records()).items() if n > 1)
        for message, has_facts in (("T101", True), ("订单号是T101", True), ("C00366", True),
                                   (several, False)):
            with self.subTest(message=message):
                self.ask("我吃完拉肚子", say("您反映身体不适。"))
                record = self.records()[-1]
                reply = self.ask(message)  # an empty script: the model is not called
                self.assertEqual(reply, texts.reply("id_added", "zh", case=record["case"]))
                added = self.records()[-1]
                self.assertEqual((added["type"], added["case"]), ("supplement", record["case"]))
                self.assertEqual(isinstance(added["data"], dict), has_facts)
                self.assertIsNone(self.agent.session.waiting_case)

    def test_other_next_messages_add_nothing(self):
        for message in ("thanks", "where is T101?"):
            with self.subTest(message=message):
                self.ask("I vomited", say("You reported feeling unwell."))
                count = len(self.records())
                self.ask(message, say("ok"))
                self.ask("T101", say("ok"))  # too late: only the next message is waited for
                self.assertEqual(len(self.records()), count)

    # Session, log and command line

    def test_session_holds_only_listed_state(self):
        self.assertEqual({f.name for f in dataclasses.fields(Session)}, {
            "session_id", "turn", "previous_message", "previous_language", "waiting_case"})
        self.ask("status of T101?", use("lookup_order", id="T101"), say("T101 was delivered."))
        self.ask("and the total of that one?", say("Please send the order ID."))
        self.assertEqual(len(self.requests[0]), 1)
        self.assertNotIn("T101", self.views_sent())

    def test_trace_holds_full_tool_results(self):
        reply = self.ask("T10001 的状态", use("lookup_order", id="T10001"), say("状态无法确认。"))
        result = lookup(self.dataset, "T10001")
        (call,) = self.events("tool_call")
        self.assertEqual(call["view"], result.view)
        self.assertEqual(call["notes"], [vars(note) for note in result.notes])
        self.assertEqual([e["event"] for e in self.lines(self.trace_log)], [
            "question", "model_call", "tool_call", "model_call", "decision", "decision", "reply"])
        self.assertEqual(self.events("reply")[0]["text"], reply)

    def test_missing_prompt_file_stops_the_program(self):
        with self.assertRaises(FileNotFoundError):
            load_prompt("en", self.trace_log.parent)

    def test_chinese_wording_only_for_chinese_replies(self):
        wording = (PACKAGE / "chinese.txt").read_text(encoding="utf-8")
        for status, chinese in texts.STATUS_NAMES_ZH.items():
            self.assertIn(f"{status} {chinese}", " ".join(wording.split()))
        for message, expected in (("你好", True), ("hello", False)):
            with patch.object(llm, "call", return_value=FAILURE) as call:
                self.agent.handle(message)
            self.assertEqual(wording in call.call_args.args[0], expected)

    def test_request_has_prompt_and_skills_and_model_blocks_go_back_unchanged(self):
        """One turn through the real SDK, with a fake network."""
        thinking = {"type": "thinking", "thinking": "", "signature": "abc"}
        tool_use = {"type": "tool_use", "id": "toolu_1", "name": "lookup_order",
                    "input": {"id": "T101"}}
        answers = [([thinking, tool_use], "tool_use"),
                   ([{"type": "text", "text": "T101 was delivered."}], "end_turn")]
        bodies = []

        def handler(request):
            bodies.append(json.loads(request.content))
            content, reason = answers.pop(0)
            return httpx2.Response(200, json={
                "id": "msg_1", "type": "message", "role": "assistant", "model": llm.MODEL,
                "content": content, "stop_reason": reason, "stop_sequence": None,
                "usage": {"input_tokens": 1, "output_tokens": 1}})

        stub = anthropic.Anthropic(api_key="test-key", http_client=anthropic.DefaultHttpxClient(
            transport=httpx2.MockTransport(handler)))
        with (patch.object(llm, "client", lambda: stub),
              patch.dict(os.environ, {"ANTHROPIC_API_KEY": "test-key"})):
            self.assertEqual(self.agent.handle("status of T101?"), "T101 was delivered.")
        for body in bodies:
            for name in ("prompt.txt", "skills/food-safety.md", "skills/issue-handling.md"):
                self.assertIn((PACKAGE / name).read_text(encoding="utf-8"), body["system"])
            # Nothing in an English turn gives the model a Chinese word.
            self.assertNotRegex(json.dumps(body, ensure_ascii=False), CHINESE)
        _, assistant, results = bodies[1]["messages"]
        sent = [{k: v for k, v in block.items() if v is not None} for block in assistant["content"]]
        self.assertEqual(sent, [thinking, tool_use])
        (block,) = results["content"]
        self.assertEqual((block["type"], block["tool_use_id"]), ("tool_result", "toolu_1"))
        self.assertEqual(json.loads(block["content"]), lookup(self.dataset, "T101").view)

    def test_exit_commands_eof_and_interrupt(self):
        for ending in ("exit", " QUIT ", "退出", EOFError, KeyboardInterrupt):
            with (self.subTest(ending=ending),
                  patch.object(command_line, "Agent") as agent,
                  patch("builtins.input", side_effect=["hello", "  ", ending]),
                  redirect_stdout(io.StringIO()) as shown):
                agent.return_value.handle.return_value = "the reply"
                command_line.main()
                agent.return_value.handle.assert_called_once_with("hello")
                self.assertIn("the reply", shown.getvalue())


if __name__ == "__main__":
    unittest.main()
