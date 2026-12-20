# Restaurant Customer Support Agent

A command-line support agent for a restaurant chain. It answers questions
about orders in Chinese or English, based only on the order records in
`raw_data/restaurant_orders.csv`. It is read-only: it cannot change, refund
or cancel an order.

**Status:** in development. Data loading, the field-level trust checks, the
data validation tool, order lookup, filtered retrieval, statistics, the
data-quality listing, the output check, food-safety records, next-step advice,
the trace log, the language-model call, its tool definitions and the
conversation loop, the system prompt and the skills are done. The agent runs from
the command line. Evaluation cases exist for English; replies in Chinese have
only been tried in short sessions so far.

## Running the agent

After the setup below, set the API key in the terminal and start the agent. The
key is read from the environment only; do not write it into a file.

```
read -rs ANTHROPIC_API_KEY && export ANTHROPIC_API_KEY    # paste the key, then Enter
.venv/bin/python -m support_agent
```

Type `exit`, `quit` or `退出` to leave. Questions are sent to the model provider
and kept in local logs under `output/`, so **do not enter payment details**.

## Development

Requires Python 3.13. The only direct dependency is the model provider's SDK;
`requirements.txt` pins it and the packages it needs. From the project root:

```
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest               # run the tests
.venv/bin/python -m tools.validate_data    # regenerate the validation report
.venv/bin/python -m tools.run_eval         # run the evaluation cases (needs the API key, costs a little)
```

## Code layout

- `support_agent/`: the agent
  - Functions the language model can call as tools: `lookup.py` (one
    order), `filters.py` (orders matching a condition), `stats.py` (counts and
    totals), `quality.py` (records that cannot be fully relied on),
    `escalation.py` (food-safety records, written to a local log), `advice.py`
    (the next step for a customer issue)
  - Conversation: `__main__.py` (command line), `agent.py` (one turn, from the
    message to the complete reply)
  - Instructions for the language model: `prompt.txt`, `chinese.txt` (terms for
    Chinese replies), `skills/` (food safety, issue handling)
  - Language model: `llm.py` (the model call), `tools.py` (describes the tools
    to the model, checks its requests and runs them)
  - Shared code: `data.py` (loads the data and marks unreliable fields),
    `texts.py` (fixed sentences in Chinese and English), `guard.py` (checks the
    numbers, IDs and language of a reply), `trace.py` (local log of every run)
- `tests/`: automated tests; `reference.py` computes the expected answers
  separately from the agent, and `eval_cases.json` holds the conversations for
  the evaluation with the real model
- `tools/`: scripts run by a developer, not by the agent

The full list of tools is in the [design](docs/design.md).

## Documents

- [Requirements](docs/requirements.md): what the agent must and must not do
- [Design](docs/design.md): modules, interfaces and test strategy
- [Data validation decisions](docs/data_validation_decisions.md): which fields
  are trusted, and why
- [Data validation report](docs/data_validation_report.md): generated check
  results
- [Development plan](plan.md): steps and progress
