"""The only function that calls the language model."""

import math
import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache

import anthropic

MODEL = "claude-haiku-5-5"
EFFORT = "medium"
MAX_TOKENS = 16_000  # a limit, not a target; the model's thinking counts too
TIMEOUT = 30.0       # seconds per attempt
RETRY_WAIT = 1        # seconds before the one retry, unless a rate limit names its own
MAX_WAIT = 30         # a rate limit asking for more is not waited for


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


def call(system: str, messages: list[dict], tools: list[dict],
         on_wait: Callable[[int], None] = lambda seconds: None) -> ModelResponse | ModelFailure:
    """`on_wait` is told the seconds asked for when the provider limits the rate."""
    start = time.monotonic()

    def log(input_tokens=None, output_tokens=None, stop_reason=None):
        return {"model": MODEL, "input_tokens": input_tokens, "output_tokens": output_tokens,
                "duration": round(time.monotonic() - start, 3), "stop_reason": stop_reason}

    if not os.environ.get("ANTHROPIC_API_KEY"):
        return ModelFailure("missing_api_key", "ANTHROPIC_API_KEY is not set", log())
    try:
        response = send(on_wait, model=MODEL, max_tokens=MAX_TOKENS,
                        output_config={"effort": EFFORT},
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


def send(on_wait: Callable[[int], None], **request) -> anthropic.types.Message:
    """Send the request, with one retry. The SDK's own retries are off: it would
    wait as long as a rate limit asks, without telling anyone."""
    create = client().with_options(timeout=TIMEOUT, max_retries=0).messages.create
    try:
        return create(**request)
    except anthropic.RateLimitError as error:
        if error.response.headers.get("x-should-retry") == "false":
            raise
        seconds = wait_asked_for(error)
        on_wait(seconds)
        if seconds > MAX_WAIT:
            raise
    except (anthropic.APIConnectionError, anthropic.InternalServerError):  # includes timeouts
        seconds = RETRY_WAIT
    time.sleep(seconds)
    return create(**request)


def wait_asked_for(error: anthropic.RateLimitError) -> int:
    try:
        return max(RETRY_WAIT, math.ceil(float(error.response.headers["retry-after"])))
    except (KeyError, ValueError, OverflowError):  # no header, or not a number of seconds
        return RETRY_WAIT
