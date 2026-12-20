"""Reply language and fixed texts in Chinese and English.

The wording is defined in section 6 of docs/requirements.md.
"""

import re

from support_agent.data import Note

CHINESE = re.compile(r"[\u4e00-\u9fff]")
BARE_ID = re.compile(r"\W*[TC][0-9]+\W*", re.IGNORECASE)

# N-1 to N-6, by the reason of the flag.
FLAG_TEXTS = {
    "unknown_status": {
        "zh": "{id} 的订单状态记录为“{raw}”，不是有效的订单状态，无法确认是否已送达，需要核实。",
        "en": 'The status of {id} is recorded as "{raw}", which is not a valid order status. '
              "Delivery cannot be confirmed. This needs verification.",
    },
    "negative_total": {
        "zh": "{id} 的订单总额记录为“{raw}”，金额不应为负数，需要核实。",
        "en": 'The order total of {id} is recorded as "{raw}", but a total cannot be negative. '
              "This needs verification.",
    },
    "estimate_before_order": {
        "zh": "{id} 的预计送达时间（{estimated}）早于下单时间（{ordered}），无法判断哪个有误，需要核实。",
        "en": "The estimated delivery time of {id} ({estimated}) is before its order time "
              "({ordered}). It is unknown which one is wrong. This needs verification.",
    },
    "missing_delivered_at": {
        "zh": "{id} 的状态为已送达，但缺少实际送达时间，需要核实。",
        "en": "{id} is marked Delivered, but its delivery time is missing. "
              "This needs verification.",
    },
    "refund_above_total": {
        "zh": "{id} 的退款金额记录为“{raw}”，高于订单总额，无法确认是否有退款，需要核实。",
        "en": 'The refund of {id} is recorded as "{raw}", which is above the order total. '
              "Whether there was a refund cannot be confirmed. This needs verification.",
    },
    "missing_order_id": {
        "zh": "客户 {customer} 的这条记录缺少订单号，需要核实。",
        "en": "This record of customer {customer} has no order ID. This needs verification.",
    },
}

NOTE_TEXTS = {
    "merged": {  # N-7
        "zh": "{id} 在原始数据中有 {rows} 行完全相同的记录，已合并为一个订单。",
        "en": "{id} appears in {rows} identical rows in the source data, merged into one order.",
    },
}


def language(message: str, previous: str | None = None) -> str:
    """Language of fixed text: "zh" or "en". A bare ID keeps the previous one."""
    if CHINESE.search(message):
        return "zh"
    if previous and BARE_ID.fullmatch(message):
        return previous
    return "en"


def render(note: Note, lang: str) -> str:
    if note.kind == "flagged_record":
        return _flagged_record(note.params, lang)
    return NOTE_TEXTS[note.kind][lang].format(**note.params)


def _flagged_record(params: dict, lang: str) -> str:
    """One sentence per problem; the two contradicting times share one."""
    raw = {flag["field"]: flag["raw"] for flag in params["flags"]}
    sentences = []
    for flag in params["flags"]:
        reason = flag["reason"]
        if reason == "missing":
            reason = f"missing_{flag['field']}"
        sentences.append(FLAG_TEXTS[reason][lang].format(
            id=params["id"],
            customer=params["customer"],
            raw=flag["raw"],
            estimated=_time(raw.get("estimated_delivery_at", "")),
            ordered=_time(raw.get("order_created_at", "")),
        ))
    return "\n".join(dict.fromkeys(sentences))


def _time(raw: str) -> str:
    """2026-12-04T23:10:00 -> 2026-12-04 23:10"""
    return raw[:16].replace("T", " ")
