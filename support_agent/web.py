"""Local web page: python -m support_agent.web [port]

Another way into Agent.handle: the rules, checks and logs are those of the
command line. It can be reached from this computer only.
"""

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from support_agent import data
from support_agent.agent import Agent

HOST = "127.0.0.1"
PORT = 8000
PAGE = Path(__file__).with_name("web.html")


class Server(ThreadingHTTPServer):
    def __init__(self, port: int, dataset: data.Dataset, **agent_options):
        super().__init__((HOST, port), Handler)
        self.dataset = dataset
        self.agent_options = agent_options  # log paths, set by the tests
        self.agents = {}                    # one conversation per open page
        self.lock = threading.Lock()        # one message at a time


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if not self.local() or self.path != "/":
            return self.send_error(404)
        self.start("text/html")
        self.wfile.write(PAGE.read_bytes())

    def do_POST(self) -> None:
        # Another site cannot send JSON here without a permission that is never given.
        if (not self.local() or self.path != "/ask"
                or self.headers.get("Content-Type") != "application/json"):
            return self.send_error(404)
        try:
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            page, message = body["page"], body["message"].strip()
        except (ValueError, KeyError, TypeError, AttributeError):
            return self.send_error(400)
        if not isinstance(page, str) or not message:
            return self.send_error(400)

        # One JSON object per line, so that a notice is shown before the reply is ready.
        self.start("application/x-ndjson")
        with self.server.lock:
            agent = self.server.agents.get(page)
            if agent is None:
                agent = Agent(self.server.dataset, **self.server.agent_options)
                self.server.agents[page] = agent
            agent.notify = lambda text: self.write_line({"notice": text})
            self.write_line({"reply": agent.handle(message)})

    def local(self) -> bool:
        """False for a request that reached this computer through another host name."""
        port = self.server.server_port
        return self.headers.get("Host") in (f"{HOST}:{port}", f"localhost:{port}")

    def start(self, content_type: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.end_headers()

    def write_line(self, entry: dict) -> None:
        self.wfile.write((json.dumps(entry, ensure_ascii=False) + "\n").encode())
        self.wfile.flush()

    def log_message(self, *args) -> None:
        pass  # the trace log records what matters


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else PORT
    dataset = data.load()
    Agent(dataset)  # stops here, not at the first question, if a prompt file is missing
    with Server(port, dataset) as server:
        print(f"Open http://{HOST}:{server.server_port} in a browser. Press Ctrl-C to stop.")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print()


if __name__ == "__main__":
    main()
