"""Check the model's text: its values against the tool results, and its language."""

import json
import re
from decimal import Decimal

from support_agent.data import Dataset
from support_agent.lookup import extract_ids

# Order, customer and restaurant IDs.
ID = re.compile(r"(?<![A-Za-z0-9])[TCR][0-9]+(?![A-Za-z0-9])", re.IGNORECASE)
NUMBER = re.compile(r"(\$\s*)?(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)")

CHINESE = re.compile(r"[\u4e00-\u9fff]+")
# Single letters are left out: "T" and "C" are used to describe IDs.
ENGLISH = re.compile(r"[A-Za-z_]{2,}")


def check(reply: str, views: list[dict], message: str = "") -> list[str]:
    """Return the IDs and numbers in the reply that no tool result contains.
    Order and customer IDs of the asker's message may be repeated; its numbers may not."""
    results = json.dumps(views, ensure_ascii=False)
    order_ids, customer_ids = extract_ids(message)
    known_ids = {*find_ids(results), *order_ids, *customer_ids}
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


def mixed_language(reply: str, lang: str, allowed: set[str]) -> list[str]:
    """Chinese in an English reply, or English words in a Chinese one, apart from
    the allowed ones: words of the order records and of the asker's message."""
    if lang == "en":
        found = CHINESE.findall(reply)
    else:
        found = [word for word in ENGLISH.findall(reply) if word.lower() not in allowed]
    return list(dict.fromkeys(found))


def english_words(text: str) -> set[str]:
    return {word.lower() for word in ENGLISH.findall(text)}


def words_in_data(dataset: Dataset) -> set[str]:
    """Every English word in the values and column names of the records."""
    return {word for record in dataset.records
            for item in record.values.items() for text in item
            for word in english_words(text)}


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
