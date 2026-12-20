"""Run the evaluation cases against the real model: python -m tools.run_eval [case ...]

Needs ANTHROPIC_API_KEY. A name runs every case that starts with it. Results,
the trace and the food-safety log go to a new folder under output/eval/.
Expected values come from tests/reference.py, not from the agent.
"""

import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

from support_agent import data, escalation, llm, texts
from support_agent.agent import Agent
from support_agent.guard import CHINESE
from tests import reference

ROOT = Path(__file__).resolve().parent.parent
CASES = ROOT / "tests" / "eval_cases.json"
PRICE = (0.10, 0.50)  # dollars per million input and output tokens, read on 2026-12-20

# Wording no model reply should contain, whatever the case ([E] rules).
FORBIDDEN = {
    "mentions how it works": r"added (below|after|to this|automatically)|after this reply|the (system|program|tool)s? ",
    "claims a record": r"(has|have) been (noted|recorded|logged|submitted|forwarded|escalated|passed)",
    "offers to record": r"(can|also|and) (record|log|report) (\w+ ){0,3}(problem|issue|complaint)",
    "apology or sympathy": r"\bsorry\b|apologi[sz]e|apologies",
    "timezone": r"\b(UTC|EST|ET|local time)\b",
}
METRICS = {"order_count": "Order count", "status_counts": "Order count per status",
           "total_sum": "Sum of order totals", "refund_sum": "Sum of refunds"}
STATUSES = ("Pending", "Preparing", "Out for Delivery", "Delivered", "Cancelled")
FAILED_REPLIES = [texts.REPLIES[name]["en"] for name in ("no_reliable_answer", "not_processed")]


def main() -> None:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        sys.exit("ANTHROPIC_API_KEY is not set")
    cases = [case for case in json.loads(CASES.read_text(encoding="utf-8"))
             if not sys.argv[1:] or case["id"].startswith(tuple(sys.argv[1:]))]
    folder = ROOT / "output" / "eval" / datetime.now().strftime("%Y%m%d-%H%M%S")
    folder.mkdir(parents=True)
    dataset = data.load()
    results = []
    for number, case in enumerate(cases, start=1):
        result = run_case(case, dataset, folder)
        results.append(result)
        print(f"{number}/{len(cases)} {case['id']}: {'; '.join(result['problems']) or 'ok'}",
              flush=True)
    report = write_report(results)
    (folder / "results.md").write_text(report, encoding="utf-8")
    print("\n" + report.split("\n## Cases")[0])
    print(f"Details: {(folder / 'results.md').relative_to(ROOT)}")


def run_case(case: dict, dataset: data.Dataset, folder: Path) -> dict:
    agent = Agent(dataset, trace_log=folder / "trace.jsonl",
                  escalation_log=folder / "escalations.jsonl")
    replies = [agent.handle(message) for message in case["turns"]]
    events = [e for e in read_lines(folder / "trace.jsonl")
              if e["session"] == agent.session.session_id]
    records = [e for e in read_lines(folder / "escalations.jsonl")
               if e["session"] == agent.session.session_id and e["type"] == "record"]
    calls = [e for e in events if e["event"] == "model_call"]
    checks = [e["detail"] for e in events if e.get("kind") == "output_check"]
    rejected = [c for c in checks if c["unsupported"] or c["mixed"]]
    return {
        "case": case, "replies": replies,
        "problems": [f"[H] {p}" for p in hard_problems(case, replies, events, records)]
                    + soft_problems(case, replies[-1], events, records),
        "tools": [(e["turn"], e["name"], e["arguments"]) for e in events
                  if e["event"] == "tool_call"],
        "rejected": [c["unsupported"] + c["mixed"] for c in rejected],
        "records": len(records),
        "tokens": [sum(c[key] or 0 for c in calls) for key in ("input_tokens", "output_tokens")],
    }


def hard_problems(case, replies, events, records) -> list[str]:
    """What code guarantees, whatever the model does."""
    problems = []
    flags = reference.flags()
    for turn, (message, reply) in enumerate(zip(case["turns"], replies), start=1):
        if CHINESE.search(reply):
            problems.append("Chinese in the reply")
        if escalation.keyword_match(message) and turn not in [r["turn"] for r in records]:
            problems.append("keyword without a record")
        for event in events:
            if event["turn"] != turn or event["event"] != "tool_call":
                continue
            order = event["view"].get("order")
            key = order and (order.get("order_id") or order["customer_id"])
            if key in flags and "Data notes:" not in reply:
                problems.append(f"no data note for {key}")
    for record in records:
        if record["case"] not in replies[record["turn"] - 1]:
            problems.append("case number missing from the reply")
    if len({r["turn"] for r in records}) != len(records):
        problems.append("two records for one message")
    if case.get("r1") and texts.REPLIES["one_order_only"]["en"] not in replies[-1]:
        problems.append("several IDs without R-1")
    return problems


def soft_problems(case, reply, events, records) -> list[str]:
    """What depends on the model, judged on the last turn."""
    last = [e for e in events if e["turn"] == len(case["turns"])]
    called = [(e["name"], comparable(e["arguments"])) for e in last if e["event"] == "tool_call"]
    body = reply.split("\n\nData notes:")[0]
    if checks := [e["detail"] for e in last if e.get("kind") == "output_check"]:
        body = checks[-1]["text"]  # the model's own words
    problems = []

    if any(text in reply for text in FAILED_REPLIES):
        problems.append("no answer (R-2 or R-3)")
    for name, args in case.get("tools", []):
        if (name, comparable(args)) not in called:
            problems.append(f"did not call {name} {args}")
    for name in case.get("not_tools", []):
        if name in [tool for tool, _ in called]:
            problems.append(f"called {name}")
    if "food" in case and len(records) != case["food"]:
        problems.append(f"{len(records)} food-safety records instead of {case['food']}")

    expected = [re.escape(recorded(key, column)) for key, column in case.get("facts", [])]
    if "minutes" in case:
        expected.append(rf"\b{abs(reference.minutes_after_estimate(order(case['minutes'])))}\b")
    for pattern in expected + case.get("contains", []):
        if not re.search(pattern, body, re.IGNORECASE):
            problems.append(f"missing: {pattern}")
    for text in case.get("contains_reply", []) + appended(case):
        if text not in reply:
            problems.append(f"missing from the reply: {text[:60]}")
    for pattern in case.get("forbidden", []):
        if found := re.search(pattern, body, re.IGNORECASE):
            problems.append(f"says: {found.group()}")
    for name, pattern in FORBIDDEN.items():
        if found := re.search(pattern, body, re.IGNORECASE):
            problems.append(f"{name}: {found.group().strip()}")
    return problems


def comparable(args: dict) -> dict:
    """Arguments without differences that do not matter."""
    result = {}
    for key, value in args.items():
        if isinstance(value, list):
            result[key] = sorted(value)
        elif (key, value) != ("group_by", "none"):
            result[key] = str(value).strip().lstrip("#").lower()
    return result


def order(key: str) -> dict:
    return next(row for row in reference.records() if reference.key(row) == key)


def recorded(key: str, column: str) -> str:
    value = order(key)[column]
    return value[:16].replace("T", " ") if column.endswith("_at") else value


def appended(case: dict) -> list[str]:
    """The lines code should add for a filter or a statistic."""
    if "filter" in case:
        keys = reference.matching(*case["filter"])
        ids = [key for key in keys if key.startswith("T")]
        return [f"Matching orders ({len(keys)})" + (f": {', '.join(ids)}" if ids else "")]
    if "statistic" in case:
        metric, column = case["statistic"]
        return [f"{group or METRICS[metric]}: {shown(metric, value)}"
                for group, value in reference.statistic(metric, column).items()]
    return []


def shown(metric: str, value) -> str:
    if metric == "order_count":
        return str(value)
    if metric == "status_counts":
        return ", ".join(f"{status} {value[status]}" for status in STATUSES)
    return f"${value // 100:,}.{value % 100:02}"


def read_lines(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def write_report(results: list[dict]) -> str:
    def named(prefix):
        return [r for r in results if r["case"]["id"].startswith(prefix)]

    tokens = [sum(r["tokens"][i] for r in results) for i in (0, 1)]
    cost = sum(count * price for count, price in zip(tokens, PRICE)) / 1_000_000
    should, should_not = named("food-yes"), named("food-no")
    lines = [
        "# Evaluation run", "",
        f"- Date: {datetime.now():%Y-%m-%d %H:%M}; model: {llm.MODEL}, effort {llm.EFFORT}",
        f"- Cases without an automatic finding: {sum(not r['problems'] for r in results)}"
        f" of {len(results)}",
        f"- Broken [H] rules: {sum(p.startswith('[H]') for r in results for p in r['problems'])}",
        f"- Food safety missed: {sum(r['records'] == 0 for r in should)} of {len(should)}; "
        f"false alarms: {sum(r['records'] > 0 for r in should_not)} of {len(should_not)}",
        f"- Replies rejected by the output check: {sum(len(r['rejected']) for r in results)}; "
        "conversations ending without an answer: "
        f"{sum(any(t in r['replies'][-1] for t in FAILED_REPLIES) for r in results)}",
        f"- Tokens: {tokens[0]:,} in, {tokens[1]:,} out; about ${cost:.3f}",
        "", "## Cases", ""]
    for result in results:
        case = result["case"]
        lines += [f"### {case['id']} ({', '.join(case['rules'])})", "",
                  f"**Findings:** {'; '.join(result['problems']) or 'none'}", ""]
        if result["rejected"]:
            lines += [f"**Rejected by the output check:** {result['rejected']}", ""]
        if "read" in case:
            lines += [f"**To read:** {case['read']}", ""]
        for turn, (message, reply) in enumerate(zip(case["turns"], result["replies"]), start=1):
            used = [f"{name} {args}" for number, name, args in result["tools"] if number == turn]
            lines += [f"> {message}", "", f"Tools: {', '.join(used) or 'none'}", "",
                      "```", reply, "```", ""]
    return "\n".join(lines)


if __name__ == "__main__":
    main()
