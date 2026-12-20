# Restaurant Customer Support Agent

A support agent for a restaurant chain, used from the command line or a local web
page. It answers questions about orders in English or Chinese, using only the records in
`raw_data/restaurant_orders.csv`. It can:

- look up an order by order ID or customer ID
- list orders by one condition: status, channel, restaurant, city, issue label or date
- count orders and add up order totals and refunds, overall or by group
- point out records that cannot be fully relied on, and say why
- record food-safety reports in a local log (simulated: nobody is notified)
- give a fixed next step for other customer issues

It is read-only: it cannot change, cancel or refund an order.

**Status:** working version. Evaluation cases exist for English only; replies in
Chinese have only been tried in short sessions.

## Setup

You need Python 3.13 and an Anthropic API key. Developed and tested on macOS.
From the project root:

```
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest    # no API key needed
```

## Running the agent

The key is read from the environment only; do not write it into a file.

```
read -rs ANTHROPIC_API_KEY && export ANTHROPIC_API_KEY    # paste the key, then Enter
.venv/bin/python -m support_agent
```

Type `exit`, `quit` or `退出` to leave. If every message gets "Your message could
not be processed this time", check the key first; the cause is in
`output/trace.jsonl`.

The same agent also has a web page, reachable from this computer only:

```
.venv/bin/python -m support_agent.web    # then open http://127.0.0.1:8000
```

Press `Ctrl-C` to stop it. To use another port, add its number to the command.
Reloading the page starts a new conversation.

Messages are sent to the model provider and kept in local logs under `output/`.
**Do not enter payment details.**

## Example sessions

Replies from real runs. The model's wording varies; the parts added by code do not.

An order with an unreliable field:

```
> Was T10001 delivered?
The order status for T10001 cannot be confirmed from the data, so I cannot say whether the order was delivered. The order record shows a delivery time of 2026-12-13 05:27, which is 20 minutes before the estimated delivery time of 2026-12-13 05:47.

Data notes:
The status of T10001 is recorded as "Lost in Space", which is not a valid order status. Delivery cannot be confirmed. This needs verification.
```

A list:

```
> List all cancelled orders.
Here are the results.

Filter: status = Cancelled
Matching orders (3): T103, T10067, T10017

Data notes:
T10001 is not included: its recorded status "Lost in Space" is unreliable.
```

A food-safety report, completed by the next message:

```
> I got food poisoning from your burger
You reported food poisoning from a burger.

This has been recorded as food-safety case CASE-0a967fe7 (a simulated record that needs human follow-up). If you feel seriously unwell, please seek medical care.

Please send the order number so it can be added to the record.

> order number is T10055
The information has been added to case CASE-0a967fe7.
```

## How it works

```
message -> food-safety keyword match -> language model <-> tools
        -> output check -> code adds exact content -> reply
```

- **Code handles whatever has to be exact.** The model interprets the question,
  chooses tools and words the answer. Code does every calculation and adds order
  lists, statistics, data notes and fixed sentences itself.
- **Limits are enforced by code, not by the prompt.** No tool can change an
  order, so no wording of a message can make the agent do it.
- **Replies are checked before they are shown.** A number or ID that is not in
  the tool results is rejected (IDs from the message may be repeated). The model
  rewrites once; after that a fixed reply is sent.
- **Trust is decided per field.** A negative total makes that total unreliable,
  not the whole order. Nothing is repaired or guessed.
- **Food safety has two detectors,** a keyword match and the model. Either one
  creates the record.

## Assumptions

- "Now" is the latest event in the data, 2026-12-14 18:50, not the real clock.
- The estimated delivery time is the promised time, and amounts are in US dollars.
- The handling rules and next-step sentences were written for this project; they
  are not a restaurant's actual policy.

## Known limitations

- There is no identity check: anyone who can run the agent can query any order.
- Card numbers are not masked in the logs or in what is sent to the provider.
- Threats to personal safety are not recognised, and food-safety detection can
  miss unusual wording.
- The output check confirms that a value exists in the data, not that it is used
  for the right field or order.
- The model may mention more than was asked, or word something imprecisely.
- There is no conversation history: apart from an ID sent right after a question,
  each message must name its order.
- Only one filter condition at a time; no averages, trends or late-delivery counts.

The full list is in section 8 of the [requirements](docs/requirements.md).

## Development

```
.venv/bin/python -m tools.validate_data    # regenerate the data validation report
.venv/bin/python -m tools.run_eval         # run the evaluation cases (needs the API key, costs a little)
```

- `support_agent/`: the agent, its web page, its system prompt and two skills
- `tests/`: unit tests, the evaluation cases, and `reference.py`, which computes
  the expected answers separately from the agent
- `tools/`: scripts run by a developer, not by the agent

## Documents

- [Requirements](docs/requirements.md): what the agent must and must not do
- [Design](docs/design.md): modules, tools and test strategy
- [Data validation decisions](docs/data_validation_decisions.md): which fields are trusted, and why
- [Data validation report](docs/data_validation_report.md): generated check results
- [Development plan](plan.md): steps and progress

## License

[MIT](LICENSE)
