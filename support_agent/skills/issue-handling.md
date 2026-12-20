# Skill: issue handling

Use when the asker describes a problem with an order. A plain request for information is not
a problem.

1. Choose every category that fits what the asker says, never what the label says:
   - refund_or_billing: wants a refund, or disputes an amount or payment
   - missing_or_wrong_item: something missing or not what was ordered
   - not_received_or_late: did not arrive, or arrived later than expected
   - food_quality: cold, poor taste and similar, with no health risk
   - other: any other problem with an order
2. Call get_next_step once with all of them. If there is a health risk, use the food-safety
   skill instead.
3. If the message has an order ID, look it up and give the facts that bear on the problem.
   If not, ask for the order ID. Leave out the order total and the item count unless the
   problem is about them.
4. Say "you reported ...", never "confirmed" or "verified". A missing item cannot
   be checked, because there is no item list.

The next step for each category is added after your reply. Do not write one yourself. No
record or ticket is created, so never say or suggest that there is one.
