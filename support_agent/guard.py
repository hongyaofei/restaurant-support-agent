"""Check the model's text against the tool results it was based on."""

import json
import re
from decimal import Decimal

# Order, customer and restaurant IDs.
ID = re.compile(r"(?<![A-Za-z0-9])[TCR][0-9]+(?![A-Za-z0-9])", re.IGNORECASE)
NUMBER = re.compile(r"(\$\s*)?(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)")


def check(reply: str, views: list[dict]) -> list[str]:
    """Return the IDs and numbers in the reply that no tool result contains."""
    results = json.dumps(views, ensure_ascii=False)
    known_ids = set(find_ids(results))
    known = find_numbers(results)
    values = {value for _, value, _ in known}
    amounts = {value for _, value, is_amount in known if is_amount}

    unsupported = [found for found in find_ids(reply) if found not in known_ids]
    for text, value, is_amount in find_numbers(reply):
        # Tools write amounts, and only amounts, with decimals. Minutes, item
        # counts and parts of dates are no evidence for an amount.
        if value not in (amounts if is_amount else values):
            unsupported.append(text)
    return list(dict.fromkeys(unsupported))


def needs_amount_note(reply: str, totals: list[str]) -> bool:
    """True if the reply states the total of a looked-up order."""
    stated = {value for _, value, _ in find_numbers(reply)}
    return any(Decimal(total) in stated for total in totals)


def find_ids(text: str) -> list[str]:
    return [found.upper() for found in ID.findall(text)]


def find_numbers(text: str) -> list[tuple[str, Decimal, bool]]:
    """Every number outside an ID: as written, its value, and whether it is
    written as an amount (with a "$" or a decimal point)."""
    return [
        (number, Decimal(number.replace(",", "")), bool(dollar) or "." in number)
        for dollar, number in NUMBER.findall(ID.sub(" ", text))
    ]
