# Restaurant Customer Support Agent

A command-line support agent for a restaurant chain. It answers questions
about orders in Chinese or English, based only on the order records in
`raw_data/restaurant_orders.csv`. It is read-only: it cannot change, refund
or cancel an order.

**Status:** requirements and design are complete. Implementation has not
started, so there is nothing to run yet.

## Documents

- [Requirements](docs/requirements.md): what the agent must and must not do
- [Design](docs/design.md): modules, interfaces and test strategy
- [Data validation decisions](docs/data_validation_decisions.md): which fields
  are trusted, and why
- [Development plan](plan.md): steps and progress
