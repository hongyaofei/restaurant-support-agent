# Restaurant Customer Support Agent

A command-line support agent for a restaurant chain. It answers questions
about orders in Chinese or English, based only on the order records in
`raw_data/restaurant_orders.csv`. It is read-only: it cannot change, refund
or cancel an order.

**Status:** in development. Data loading, the field-level trust checks, the
data validation tool, order lookup, filtered retrieval, statistics, the
data-quality listing, the output check, food-safety records, next-step advice,
the trace log, the language-model call and its tool definitions are done. The
conversation loop is not written yet, so the agent itself cannot be run.

## Development

Requires Python 3.13. The only direct dependency is the model provider's SDK;
`requirements.txt` pins it and the packages it needs. From the project root:

```
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest               # run the tests
.venv/bin/python -m tools.validate_data    # regenerate the validation report
```

## Code layout

- `support_agent/`: the agent
  - Functions the language model can call as tools: `lookup.py` (one
    order), `filters.py` (orders matching a condition), `stats.py` (counts and
    totals), `quality.py` (records that cannot be fully relied on),
    `escalation.py` (food-safety records, written to a local log), `advice.py`
    (the next step for a customer issue)
  - Language model: `llm.py` (the model call), `tools.py` (describes the tools
    to the model, checks its requests and runs them)
  - Shared code: `data.py` (loads the data and marks unreliable fields),
    `texts.py` (fixed sentences in Chinese and English), `guard.py` (checks the
    numbers and IDs in a reply), `trace.py` (local log of every run)
- `tests/`: automated tests; `reference.py` computes the expected answers
  separately from the agent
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
