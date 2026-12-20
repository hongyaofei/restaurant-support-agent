"""Tests of the web page's server. The model is replaced by a fixed reply."""

import json
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

from support_agent import data, llm, texts, web

LOG = {"model": "stub", "input_tokens": 1, "output_tokens": 1, "duration": 0.0,
       "stop_reason": "end_turn"}
JSON = {"Content-Type": "application/json"}


class WebTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dataset = data.load()

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.server = web.Server(
            0, self.dataset, trace_log=Path(folder.name) / "output" / "trace.jsonl",
            escalation_log=Path(folder.name) / "output" / "escalations.jsonl")
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)  # runs before server_close

        self.calls = 0
        self.wait = None  # seconds of a rate limit to announce
        stub = patch.object(llm, "call", self.model)
        stub.start()
        self.addCleanup(stub.stop)

    def model(self, system, messages, schemas, on_wait):
        self.calls += 1
        if self.wait:
            on_wait(self.wait)
        return llm.ModelResponse("Noted.", [], [{"type": "text", "text": "Noted."}], LOG)

    def request(self, method, path, body=None, headers={}):
        connection = HTTPConnection(web.HOST, self.server.server_port, timeout=5)
        self.addCleanup(connection.close)
        connection.request(method, path, body, headers)
        response = connection.getresponse()
        return response.status, response.read().decode()

    def ask(self, page, message):
        body = json.dumps({"page": page, "message": message})
        status, text = self.request("POST", "/ask", body.encode(), JSON)
        self.assertEqual(status, 200)
        return [json.loads(line) for line in text.splitlines()]

    def test_page_is_served(self):
        status, text = self.request("GET", "/")
        self.assertEqual((status, text), (200, web.PAGE.read_text(encoding="utf-8")))

    def test_rate_limit_notice_comes_before_the_reply(self):
        self.wait = 5
        lines = self.ask("a", "Hello")
        self.assertEqual(lines[0], {"notice": texts.reply("rate_limited", "en", seconds=5)})
        self.assertTrue(lines[1]["reply"].startswith("Noted."))

    def test_each_page_is_its_own_conversation(self):
        first = self.ask("a", "I got food poisoning")[0]["reply"]
        self.assertIn(texts.reply("order_id_needed", "en"), first)
        self.assertNotIn("added to case", self.ask("b", "T10055")[0]["reply"])
        self.assertIn("added to case", self.ask("a", "T10055")[0]["reply"])

    def test_this_computer_only(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        body = json.dumps({"page": "a", "message": "Hello"}).encode()
        other_host = {"Host": "example.com"}
        self.assertEqual(self.request("GET", "/", headers=other_host)[0], 404)
        self.assertEqual(self.request("POST", "/ask", body, {**JSON, **other_host})[0], 404)
        self.assertEqual(
            self.request("POST", "/ask", body, {"Content-Type": "text/plain"})[0], 404)
        self.assertEqual(self.calls, 0)

    def test_bad_requests_reach_no_model(self):
        for body in (b"not json", b"{}", b'{"page": "a", "message": " "}',
                     b'{"page": 1, "message": "Hello"}', b'{"page": "a", "message": 1}'):
            with self.subTest(body=body):
                self.assertEqual(self.request("POST", "/ask", body, JSON)[0], 400)
        self.assertEqual(self.request("GET", "/../raw_data/restaurant_orders.csv")[0], 404)
        self.assertEqual(self.calls, 0)


if __name__ == "__main__":
    unittest.main()
