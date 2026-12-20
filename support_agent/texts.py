"""Reply language and fixed texts in Chinese and English.

The wording is defined in section 6 of docs/requirements.md.
"""

import re
from decimal import Decimal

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
    "condition": {  # R-10
        "zh": "条件：{field} = {value}",
        "en": "Filter: {field} = {value}",
    },
    "id_list": {  # R-11
        "zh": "共 {count} 条：{ids}",
        "en": "Matching orders ({count}): {ids}",
    },
    "excluded": {  # N-8
        "zh": "未计入 {id}：{field}的记录值“{raw}”异常。",
        "en": '{id} is not included: its recorded {field} "{raw}" is unreliable.',
    },
    "no_id_record": {  # N-9
        "zh": "其中没有订单号的记录：{count} 条（客户号 {customer}）。",
        "en": "Records without an order ID: {count} (customer {customer}).",
    },
    "date_coverage": {  # N-10
        "zh": "数据中的下单日期为 {first} 至 {last}。",
        "en": "Order dates in the data run from {first} to {last}.",
    },
    "label_meaning": {  # N-11
        "zh": "数据没有说明 `support_issue` 标签的含义，标签不代表问题已核实。",
        "en": "The data does not explain the `support_issue` label; "
              "it does not mean an issue was verified.",
    },
    "stat_value": {  # R-12
        "zh": "{metric}：{value}",
        "en": "{metric}: {value}",
    },
    "stat_heading": {  # R-13
        "zh": "{metric}（按{group}）：",
        "en": "{metric} by {group}:",
    },
    "cancelled_in_sum": {  # N-12
        "zh": "合计中包含已取消订单 {count} 个，共 {amount}。",
        "en": "Cancelled orders in this sum: {count}, totalling {amount}.",
    },
    "unknown_status_in_sum": {  # N-13
        "zh": "合计中包含 {id}，其状态异常，无法知道是否已取消。",
        "en": "This sum includes {id}, whose status is unreliable, "
              "so it is unknown whether it was cancelled.",
    },
    "issue_listing": {  # N-14
        "zh": "有异常或缺失的记录共 {count} 条：",
        "en": "Records with unreliable or missing data: {count}",
    },
    "amount_note": {  # R-5
        "zh": "说明：订单总额为订单记录中的数值，不代表实际扣款金额；"
              "数据中没有税、小费、配送费等费用明细。",
        "en": "Note: the order total is the figure in the order record, not a confirmed charge. "
              "The data has no breakdown such as tax, tip or delivery fee.",
    },
}

# R-7, by issue category.
NEXT_STEPS = {
    "refund_or_billing": {
        "zh": "这个问题需要人工核实处理。本系统无法办理退款，也不能修改订单。",
        "en": "This needs to be checked by a staff member. "
              "This system cannot issue refunds or change orders.",
    },
    "missing_or_wrong_item": {
        "zh": "订单数据里没有菜品清单，无法在这里核对菜品，需要人工核实。",
        "en": "The order data has no item list, so the items cannot be checked here. "
              "A staff member needs to verify this.",
    },
    "not_received_or_late": {
        "zh": "实际配送情况需要人工核实。",
        "en": "What happened with the delivery needs to be checked by a staff member.",
    },
    "food_quality": {
        "zh": "食品质量问题需要人工核实处理。",
        "en": "A food quality concern needs to be checked by a staff member.",
    },
    "other": {
        "zh": "这个问题需要人工核实处理。",
        "en": "This needs to be checked by a staff member.",
    },
}

# Replies and lines sent by agent.py.
REPLIES = {
    "one_order_only": {  # R-1
        "zh": "一次只能查询一个订单，请每次发送一个订单号。",
        "en": "Only one order can be checked at a time. "
              "Please send one order number per message.",
    },
    "no_reliable_answer": {  # R-2
        "zh": "这次没能给出可靠的回答，请换个问法或稍后再试。",
        "en": "A reliable answer could not be produced this time. "
              "Please rephrase or try again later.",
    },
    "not_processed": {  # R-3
        "zh": "这次没能处理您的消息，请换个问法或稍后再试。",
        "en": "Your message could not be processed this time. Please rephrase or try again later.",
    },
    "not_processed_but_recorded": {  # R-4
        "zh": "暂时无法处理您的消息。已记录为个案 {case}（模拟记录，需要人工跟进）。"
              "如有严重不适，请及时就医。",
        "en": "Your message could not be processed right now. It has been recorded as case {case} "
              "(a simulated record that needs human follow-up). "
              "If you feel seriously unwell, please seek medical care.",
    },
    "food_safety_recorded": {  # R-6
        "zh": "已记录为食品安全个案 {case}（模拟记录，需要人工跟进）。如有严重不适，请及时就医。",
        "en": "This has been recorded as food-safety case {case} "
              "(a simulated record that needs human follow-up). "
              "If you feel seriously unwell, please seek medical care.",
    },
    "order_id_needed": {  # R-8
        "zh": "请提供订单号，以便补充到该记录。",
        "en": "Please send the order number so it can be added to the record.",
    },
    "id_added": {  # R-9
        "zh": "信息已补充到个案 {case}。",
        "en": "The information has been added to case {case}.",
    },
    "rate_limited": {  # R-14
        "zh": "当前请求过多，需要等待约 {seconds} 秒。",
        "en": "Too many requests right now. A wait of about {seconds} seconds is needed.",
    },
}

NOTES_HEADING = {"zh": "数据说明：", "en": "Data notes:"}

# Names of filter conditions (R-10) and of columns left out of a result (N-8).
FIELD_NAMES = {
    "status": {"zh": "状态", "en": "status"},
    "channel": {"zh": "渠道", "en": "channel"},
    "restaurant": {"zh": "门店", "en": "restaurant"},
    "city": {"zh": "城市", "en": "city"},
    "label": {"zh": "`support_issue` 标签", "en": "`support_issue` label"},
    "date": {"zh": "下单日期", "en": "order date"},
    "order_status": {"zh": "订单状态", "en": "status"},
    "order_total_usd": {"zh": "订单总额", "en": "order total"},
    "refunded_amount_usd": {"zh": "退款金额", "en": "refund"},
    "order_created_at": {"zh": "下单时间", "en": "order time"},
}

METRIC_NAMES = {
    "order_count": {"zh": "订单数", "en": "Order count"},
    "status_counts": {"zh": "各状态订单数", "en": "Order count per status"},
    "total_sum": {"zh": "订单总额合计", "en": "Sum of order totals"},
    "refund_sum": {"zh": "退款合计", "en": "Sum of refunds"},
}

STATUS_NAMES_ZH = {
    "Pending": "待处理",
    "Preparing": "制作中",
    "Out for Delivery": "配送中",
    "Delivered": "已送达",
    "Cancelled": "已取消",
}


def language(message: str, previous: str | None = None) -> str:
    """Language of fixed text: "zh" or "en". A bare ID keeps the previous one."""
    if CHINESE.search(message):
        return "zh"
    if previous and BARE_ID.fullmatch(message):
        return previous
    return "en"


def reply(name: str, lang: str, **params) -> str:
    return REPLIES[name][lang].format(**params)


def render(note: Note, lang: str) -> str:
    if note.kind == "flagged_record":
        return _flagged_record(note.params, lang)
    if note.kind == "stat_values":
        return _stat_values(note.params, lang)
    if note.kind == "next_step":
        return NEXT_STEPS[note.params["category"]][lang]
    if note.kind == "issue_listing":
        return _issue_listing(note.params, lang)
    params = dict(note.params)
    if "amount" in params:
        params["amount"] = _amount(params["amount"])
    if "field" in params:
        if params["field"] == "order_created_at":
            params["raw"] = _time(params["raw"])
        params["field"] = FIELD_NAMES[params["field"]][lang]
    if note.kind == "id_list":
        params["ids"] = ("、" if lang == "zh" else ", ").join(params["ids"])
    text = NOTE_TEXTS[note.kind][lang].format(**params)
    # With no ID to list, the colon goes too.
    if note.kind == "id_list":
        return text.rstrip("：: ")
    if params.get("group"):
        name = FIELD_NAMES[params["group_by"]][lang]
        text = (f"{name} {params['group']}：{text}" if lang == "zh"
                else f"{name.capitalize()} {params['group']}: {text}")
    return text


def _issue_listing(params: dict, lang: str) -> str:
    return "\n".join([
        NOTE_TEXTS["issue_listing"][lang].format(count=params["count"]),
        *[_flagged_record(record, lang) for record in params["flagged"]],
        *[NOTE_TEXTS["merged"][lang].format(**order) for order in params["merged"]],
    ])


def _stat_values(params: dict, lang: str) -> str:
    """One line for a global value; a heading and one line per group otherwise."""
    metric = METRIC_NAMES[params["metric"]][lang]
    lines = []
    if params["group_by"] != "none":
        lines.append(NOTE_TEXTS["stat_heading"][lang].format(
            metric=metric, group=FIELD_NAMES[params["group_by"]][lang]))
    for item in params["values"]:
        value = item["value"]
        if params["metric"] == "status_counts":
            value = ("，" if lang == "zh" else ", ").join(
                f"{STATUS_NAMES_ZH[status] if lang == 'zh' else status} {count}"
                for status, count in value.items())
        elif params["metric"] != "order_count":
            value = _amount(value)
        lines.append(NOTE_TEXTS["stat_value"][lang].format(
            metric=item["group"] or metric, value=value))
    return "\n".join(lines)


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


def _amount(value: str) -> str:
    """11029.09 -> $11,029.09"""
    return f"${Decimal(value):,.2f}"
