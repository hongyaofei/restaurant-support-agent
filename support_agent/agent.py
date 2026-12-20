"""One turn of the conversation: from a message to the complete reply."""

import json
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from support_agent import escalation, guard, llm, texts, tools, trace
from support_agent.advice import next_steps
from support_agent.data import Dataset, Note, ToolResult
from support_agent.lookup import id_only, lookup_ids

MAX_TOOL_ROUNDS = 5

# Joined into the system prompt when the agent starts. A missing file stops the program.
# The Chinese wording is left out for English replies, so that nothing can slip in from it.
PROMPT_FILES = {
    "en": ("prompt.txt", "skills/food-safety.md", "skills/issue-handling.md"),
    "zh": ("prompt.txt", "skills/food-safety.md", "skills/issue-handling.md", "chinese.txt"),
}

LANGUAGE_NAMES = {"zh": "Chinese", "en": "English"}

# Notes that hold the result itself; the others, apart from next steps, explain it.
RESULT_NOTES = ("condition", "id_list", "stat_values")


@dataclass
class Session:
    """Everything that carries over from one message to the next."""
    session_id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    turn: int = 0
    previous_message: str | None = None
    previous_language: str | None = None
    waiting_case: str | None = None  # food-safety record waiting for its ID


class Agent:
    def __init__(self, dataset: Dataset, notify: Callable[[str], None] = print,
                 trace_log: Path = trace.LOG_PATH, escalation_log: Path = escalation.LOG_PATH):
        self.dataset = dataset
        self.notify = notify  # shows a text at once, before the reply is ready
        self.system = {lang: load_prompt(lang) for lang in PROMPT_FILES}
        self.data_words = guard.words_in_data(dataset)
        self.trace_log = trace_log
        self.escalation_log = escalation_log
        self.session = Session()

    def handle(self, message: str) -> str:
        session = self.session
        session.turn += 1
        self.log("question", text=message)
        lang = texts.language(message, session.previous_language)
        waiting, session.waiting_case = session.waiting_case, None

        # An ID sent on its own belongs to the question before it, if that had none.
        previous = session.previous_message
        if not (id_only(message) and previous and not lookup_ids(self.dataset, previous)):
            previous = None
        turn = tools.Turn(self.dataset, session.session_id, session.turn, message,
                          previous_message=previous, escalation_log=self.escalation_log)

        reply = self.answer(turn, lang, waiting)
        session.previous_message = message
        session.previous_language = lang
        self.log("reply", text=reply)
        return reply

    def answer(self, turn: tools.Turn, lang: str, waiting: str | None) -> str:
        keyword = None
        results = []  # of the tools run in this turn, kept even if the model fails later
        body = None   # stays None if the message could not be processed
        try:
            if waiting and id_only(turn.message):
                escalation.supplement(self.dataset, waiting, turn.message, turn.session,
                                      turn.number, self.escalation_log)
                self.decide("id_added", case=waiting)
                return texts.reply("id_added", lang, case=waiting)
            if keyword := escalation.keyword_match(turn.message):
                tools.record_food_safety(turn)
                self.decide("food_safety", found_by="keyword", term=keyword, case=turn.case)
            body = self.converse(turn, lang, results)
        except Exception as error:
            self.log("error", type=type(error).__name__, message=str(error))

        if body is None:
            if keyword and turn.case:
                return texts.reply("not_processed_but_recorded", lang, case=turn.case)
            body = texts.reply("not_processed", lang)
        return self.assemble(body, results, turn, lang)

    def converse(self, turn: tools.Turn, lang: str, results: list[ToolResult]) -> str | None:
        """Let the model call tools until it replies; check the reply.
        Returns the body of the reply, or None on a model failure."""
        ids = lookup_ids(self.dataset, turn.message)
        messages = [{"role": "user", "content": model_input(turn, lang)}]
        allowed_words = self.data_words | guard.english_words(turn.message)
        rounds = 0
        rewritten = False
        while True:
            response = llm.call(self.system[lang], messages, tools.SCHEMAS,
                                on_wait=lambda seconds: self.rate_limited(seconds, lang))
            self.log("model_call", **response.log)
            if isinstance(response, llm.ModelFailure):
                self.log("error", type=response.type, message=response.message)
                return None
            messages.append({"role": "assistant", "content": response.content})

            if response.tool_calls:
                rounds += 1
                if rounds > MAX_TOOL_ROUNDS:
                    self.log("error", type="too_many_tool_rounds", message=str(MAX_TOOL_ROUNDS))
                    return None
                messages.append({"role": "user", "content": [
                    self.run_tool(call, turn, results) for call in response.tool_calls]})
                continue

            if len(ids) > 1:
                self.decide("several_ids", ids=ids)
                # What the model looked at does not answer a message that is not answered.
                for result in results:
                    result.notes = [n for n in result.notes if n.kind == "next_step"]
                return texts.reply("one_order_only", lang)

            unsupported = guard.check(
                response.text, [result.view for result in results], turn.message)
            mixed = guard.mixed_language(response.text, lang, allowed_words)
            self.decide("output_check", text=response.text, unsupported=unsupported, mixed=mixed)
            if not unsupported and not mixed:
                return response.text
            if rewritten:
                return texts.reply("no_reliable_answer", lang)
            rewritten = True
            messages.append({"role": "user", "content": rewrite_request(unsupported, mixed, lang)})

    def run_tool(self, call, turn: tools.Turn, results: list[ToolResult]) -> dict:
        """Run one tool call and return the message block with its model view."""
        start = time.monotonic()
        recorded = turn.case
        result = tools.run(call.name, call.input, turn)
        self.log("tool_call", name=call.name, arguments=call.input, view=result.view,
                 notes=result.notes, duration=round(time.monotonic() - start, 3))
        results.append(result)
        if turn.case != recorded:
            self.decide("food_safety", found_by="model", case=turn.case)
        if categories := [n.params["category"] for n in result.notes if n.kind == "next_step"]:
            self.decide("category", categories=categories)
        return {"type": "tool_result", "tool_use_id": call.id,
                "content": json.dumps(result.view, ensure_ascii=False)}

    def assemble(self, body: str, results: list[ToolResult], turn: tools.Turn, lang: str) -> str:
        """Add everything that code, not the model, puts in the reply."""
        found, listings, notes, steps = [], [], [], []
        for result in results:
            # A condition and its ID list stay together.
            found.append("\n".join(
                texts.render(n, lang) for n in result.notes if n.kind in RESULT_NOTES))
            for note in result.notes:
                if note.kind == "issue_listing":
                    listings.append(texts.render(note, lang))
                elif note.kind == "next_step":
                    steps.append(note.params["category"])
                elif note.kind not in RESULT_NOTES:
                    notes.append(texts.render(note, lang))

        parts = [*unique(found), *unique(listings)]
        if notes:
            parts.append("\n".join([texts.NOTES_HEADING[lang], *unique(notes)]))
        totals = [total for result in results
                  if (total := result.view.get("order", {}).get("order_total_usd"))]
        if guard.needs_amount_note(body, totals):
            parts.append(texts.render(Note("amount_note", {}), lang))
        if steps and not turn.case:
            parts.append("\n".join(
                texts.render(note, lang) for note in next_steps(steps).notes))
        if turn.case:
            parts.append(texts.reply("food_safety_recorded", lang, case=turn.case))
            if turn.needs_id:
                parts.append(texts.reply("order_id_needed", lang))
                self.session.waiting_case = turn.case

        parts = [part for part in parts if part]
        self.decide("appended", texts=parts)
        return "\n\n".join([body, *parts])

    def rate_limited(self, seconds: int, lang: str) -> None:
        self.decide("rate_limited", seconds=seconds)
        self.notify(texts.reply("rate_limited", lang, seconds=seconds))

    def decide(self, kind: str, **detail) -> None:
        self.log("decision", kind=kind, detail=detail)

    def log(self, event_name: str, /, **data) -> None:
        trace.event(self.session.session_id, self.session.turn, event_name,
                    path=self.trace_log, **data)


def load_prompt(lang: str, folder: Path = Path(__file__).parent) -> str:
    return "\n".join((folder / name).read_text(encoding="utf-8") for name in PROMPT_FILES[lang])


def model_input(turn: tools.Turn, lang: str) -> str:
    parts = [f"<message>\n{turn.message}\n</message>",
             f"<reply_language>{LANGUAGE_NAMES[lang]}</reply_language>"]
    if turn.previous_message:
        parts.insert(0, f"<previous_message>\n{turn.previous_message}\n</previous_message>")
    return "\n".join(parts)


def rewrite_request(unsupported: list[str], mixed: list[str], lang: str) -> str:
    problems = []
    if unsupported:
        problems.append(f"These values are not in the tool results: {', '.join(unsupported)}. "
                        "Leave them out, even if the asker gave them, and describe the problem "
                        "without them. Use only values from the tool results.")
    if mixed:
        problems.append(f"These words are not {LANGUAGE_NAMES[lang]}: {', '.join(mixed)}. "
                        f"Write only in {LANGUAGE_NAMES[lang]}.")
    return " ".join([*problems, "Write the reply to the asker again."])


def unique(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))
