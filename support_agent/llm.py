"""The only function that calls the language model."""

import os
import time
from dataclasses import dataclass
from functools import cache

import anthropic

MODEL = "claude-haiku-5-5"
EFFORT = "medium"
MAX_TOKENS = 16_000  # a limit, not a target; the model's thinking counts too
TIMEOUT = 30.0       # seconds per attempt
MAX_RETRIES = 1


@dataclass(frozen=True)
class ModelResponse:
    text: str         # the reply, "" if the model only asked for tools
    tool_calls: list  # blocks with id, name and input
    content: list     # every block, to be sent back unchanged in the tool loop
    log: dict         # the fields of a model_call trace event


@dataclass(frozen=True)
class ModelFailure:
    """No usable reply. The reason is for the log, not for the asker."""
    type: str
    message: str
    log: dict


@cache
def client() -> anthropic.Anthropic:
    return anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])


def call(system: str, messages: list[dict], tools: list[dict]) -> ModelResponse | ModelFailure:
    start = time.monotonic()

    def log(input_tokens=None, output_tokens=None, stop_reason=None):
        return {"model": MODEL, "input_tokens": input_tokens, "output_tokens": output_tokens,
                "duration": round(time.monotonic() - start, 3), "stop_reason": stop_reason}

    if not os.environ.get("ANTHROPIC_API_KEY"):
        return ModelFailure("missing_api_key", "ANTHROPIC_API_KEY is not set", log())
    try:
        response = client().with_options(timeout=TIMEOUT, max_retries=MAX_RETRIES).messages.create(
            model=MODEL, max_tokens=MAX_TOKENS, output_config={"effort": EFFORT},
            system=system, messages=messages, tools=tools)
    except anthropic.AnthropicError as error:  # timeout, connection or API error
        return ModelFailure(type(error).__name__, str(error), log())

    reason = response.stop_reason
    used = log(response.usage.input_tokens, response.usage.output_tokens, reason)
    text = "".join(block.text for block in response.content if block.type == "text").strip()
    tool_calls = [block for block in response.content if block.type == "tool_use"]

    # Anything else, such as "refusal" or "max_tokens", is not a complete reply.
    if reason not in ("end_turn", "tool_use"):
        return ModelFailure(str(reason), "the model did not complete its reply", used)
    if not text and not tool_calls:
        return ModelFailure("empty_reply", "the model returned no text", used)
    return ModelResponse(text, tool_calls, response.content, used)
