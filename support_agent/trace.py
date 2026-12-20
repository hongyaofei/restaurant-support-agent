"""Trace log: one JSON line per event, kept on this computer."""

import json
from datetime import datetime
from pathlib import Path

LOG_PATH = Path(__file__).resolve().parent.parent / "output" / "trace.jsonl"

# The only fields each event may hold, so that credentials or model-internal
# reasoning cannot be logged by passing a whole request or response.
EVENTS = {
    "question": {"text"},
    "model_call": {"model", "input_tokens", "output_tokens", "duration", "stop_reason"},
    "tool_call": {"name", "arguments", "view", "notes", "duration"},
    "decision": {"kind", "detail"},
    "reply": {"text"},
    "error": {"type", "message"},
}


def event(session: str, turn: int, event_name: str, /, path: Path | None = None, **data) -> None:
    if set(data) != EVENTS[event_name]:
        raise ValueError(f"{event_name} takes exactly {sorted(EVENTS[event_name])}")
    append_line(path or LOG_PATH, {
        "time": now(), "session": session, "turn": turn, "event": event_name, **data})


def append_line(path: Path, entry: dict) -> None:
    path.parent.mkdir(exist_ok=True)
    with open(path, "a", encoding="utf-8") as file:
        # Notes are dataclasses: write them as their fields.
        file.write(json.dumps(entry, ensure_ascii=False, default=vars) + "\n")


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")
