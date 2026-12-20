"""Food-safety reports: keyword match and an append-only local log.

The record is simulated: nothing is sent to anyone.
"""

import json
import re
import uuid
from datetime import datetime
from pathlib import Path

from support_agent.data import Dataset, Record
from support_agent.lookup import extract_ids

LOG_PATH = Path(__file__).resolve().parent.parent / "output" / "escalations.jsonl"

NOT_FOUND = "provided by the asker, not found in the data"

# Explicit terms only. Negation is not handled and false positives are accepted:
# a needless record costs less than a missed report.
KEYWORDS_ZH = {
    "symptoms": "拉肚子|拉稀|腹泻|呕吐|吐了|恶心|肚子疼|肚子痛|腹痛|胃疼|胃痛|中毒|发烧|头晕"
                "|不舒服|身体不适|急诊",
    "allergy": "过敏|荨麻疹|起疹子|喉咙肿|呼吸困难",
    "foreign object": "异物|头发|虫|蟑螂|苍蝇|老鼠|玻璃|塑料片|金属片|铁丝|钢丝|石子|指甲",
    "contamination": "污染|发霉|霉斑|不卫生|不干净",
    "spoilage": "变质|馊|腐烂|过期|发臭|臭了|酸臭",
    "undercooked": "[没未].?熟|不熟(?!悉)|夹生|半生|是生的|带血|血水",
}
KEYWORDS_EN = {
    "symptoms": r"poison\w*|vomit\w*|threw up|throw(?:ing)? up|diarr\w*|nause\w*|sick|ill|unwell"
                r"|fever|dizzy|stomach ?aches?|stomach (?:pains?|cramps?)|hospital",
    "allergy": r"allerg\w*|anaphyla\w*|hives|rash|swollen|(?:trouble|difficulty) breathing",
    "foreign object": r"foreign objects?|hairs?|bugs?|insects?|(?:cock)?roach(?:es)?|flies|worms?"
                      r"|maggots?|glass|metal|pieces? of plastic|fingernails?",
    "contamination": r"contaminat\w*|mou?ld\w*|unsanitary",
    "spoilage": r"spoil\w*|rotten|rancid|expired|gone bad|went bad|(?:smell\w*|tasted?) (?:bad|off)",
    "undercooked": r"under-?cooked|uncooked|half[- ]cooked|raw|bloody|pink inside"
                   r"|(?:not|[a-z]+n't) (?:(?:fully|properly) )?cooked",
}
KEYWORDS = re.compile(
    "|".join(KEYWORDS_ZH.values())
    + "|(?<![a-z])(?:" + "|".join(KEYWORDS_EN.values()) + ")(?![a-z])",
    re.IGNORECASE)


def keyword_match(text: str) -> str | None:
    """The first food-safety term in the message, if any."""
    found = KEYWORDS.search(text.replace("’", "'"))
    return found.group() if found else None


def record(dataset: Dataset, message: str, session: str, turn: int,
           previous_message: str | None = None, path: Path = LOG_PATH) -> tuple[str, bool]:
    """Write a new record. Returns the case number and whether an ID is still needed."""
    case = f"CASE-{uuid.uuid4().hex[:8]}"
    order_id, customer_id, data = identify(dataset, message)
    append(path, {
        "type": "record", "case": case, "time": now(), "session": session, "turn": turn,
        "asker": {"message": message, "previous_message": previous_message,
                  "order_id": order_id, "customer_id": customer_id},
        "data": data,
    })
    return case, order_id is None and not isinstance(data, dict)


def supplement(dataset: Dataset, case: str, message: str, session: str, turn: int,
               path: Path = LOG_PATH) -> None:
    """Add the ID in the message to an existing record, as a new line."""
    order_id, customer_id, data = identify(dataset, message)
    append(path, {
        "type": "supplement", "case": case, "time": now(), "session": session, "turn": turn,
        "asker": {"message": message, "order_id": order_id, "customer_id": customer_id},
        "data": data,
    })


def identify(dataset: Dataset, message: str) -> tuple[str | None, str | None, dict | str | None]:
    """The one order ID in the message, or else its one customer ID, and the facts."""
    order_ids, customer_ids = extract_ids(message)
    if len(order_ids) == 1:
        found = dataset.by_order_id.get(order_ids[0])
        return order_ids[0], None, order_facts(found) if found else NOT_FOUND
    if not order_ids and len(customer_ids) == 1:
        records = dataset.by_customer_id.get(customer_ids[0], ())
        if not records:
            return None, customer_ids[0], NOT_FOUND
        return None, customer_ids[0], order_facts(records[0]) if len(records) == 1 else None
    return None, None, None


def order_facts(found: Record) -> dict:
    return {
        "values": found.values,
        "flags": {field: flag.reason for field, flag in found.flags.items()},
    }


def append(path: Path, entry: dict) -> None:
    path.parent.mkdir(exist_ok=True)
    with open(path, "a", encoding="utf-8") as file:
        file.write(json.dumps(entry, ensure_ascii=False) + "\n")


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")
