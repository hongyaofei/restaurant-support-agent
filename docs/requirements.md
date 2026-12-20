# Requirements: Restaurant Customer Support Agent

**Version:** 1.14 (approved) · **Date:** 2026-12-20

This document states **what the agent must and must not do**. It is the single source for rules and fixed reply texts. How they are implemented belongs in the design document, the order of work in `plan.md`, and the trust decisions on the data in `docs/data_validation_decisions.md`.

## 1. Purpose

A customer support agent for a restaurant chain. It answers questions about orders from the order dataset, points out data that cannot be relied on, gives one fixed next step for customer issues, and records food-safety reports for human follow-up (simulated).

## 2. Scope and data

### 2.1 Users and interface

- The agent is used through a command line, or through a web page served on the same computer only.
- This version has no identity or roles: whoever asks may query any order and the statistics. A reply contains only what is relevant to the question.
- Chinese and English are supported.

### 2.2 In scope

Order lookup, filtered retrieval, statistics, data-quality listing, food-safety escalation (simulated), next-step advice, a trace log, refusal of actions the agent must not perform, and asking for missing information.

### 2.3 Out of scope

- Any write action: changing or cancelling orders, issuing refunds.
- A real handoff to staff, notifications, or response-time commitments.
- Any data source other than the dataset, and information it does not contain: menu, item details, opening hours, courier location, delay cause, weather, tax, tip, fees, promotions, invoices, receipts, payment method.
- Everything listed in the Backlog.

### 2.4 Data

- Source: `raw_data/restaurant_orders.csv`, 101 rows and 14 columns. The file is never modified.
- After merging one identical duplicate row there are 100 records.
- Five stores (New York, Brooklyn, Jersey City, Hoboken, Newark); store ID and city correspond one to one.
- **"Now" is the data snapshot time, 2026-12-14 18:50** (the latest actual recorded event), not the real clock.

## 3. Principles and conventions

1. Every restriction and rule is enforced in code wherever possible. A capability the agent must not have is not provided as a tool. Prompts are not security boundaries.
2. All computation is done by code. The language model only interprets questions, chooses tools and words replies.
3. No data is repaired, estimated or generated.
4. Trust is decided per field, not per record.

Each rule has a stable ID and a tag:

| Tag | Meaning | Verified by |
|---|---|---|
| **[H]** | Hard guarantee, enforced in code | An automated test that tries to break it; it must pass every time |
| **[E]** | Evaluated behaviour, depends on the language model | Evaluation cases run against the real model, judged by code checks and by reading the replies |

A **[H]** rule that depends on the model recognising something (an issue category, a food-safety message) is guaranteed only after it has been recognised. Expected answers are computed independently from the raw CSV.

## 4. Functions

| ID | Function |
|---|---|
| FR-1 | **Order lookup:** by order ID or by customer ID |
| FR-2 | **Filtered retrieval:** orders matching one condition |
| FR-3 | **Statistics:** counts and amount totals, global or grouped |
| FR-4 | **Data-quality listing:** records that cannot be fully relied on, and why |
| FR-5 | **Food-safety escalation:** write a record at once and ask for a missing order ID (simulated) |
| FR-6 | **Next-step advice:** one fixed sentence per customer-issue category |
| FR-7 | **Trace log:** a local record of every run |
| FR-8 | **Skills:** two skills, food safety and issue handling, read at startup into the system prompt. Other functions are tools. Hard rules stay in code, not in skill text |
| FR-9 | **Data validation tool:** a developer-side, offline check that produces the data validation report |

## 5. Rules

### 5.1 ANS: answering and basis of answers

| ID | Rule | Tag |
|---|---|---|
| ANS-1 | Reply in Chinese to a Chinese message and in English to any other, following the asker's latest message. A bare ID (an ID-only message, LKP-8, without a prefix) keeps the language of the previous turn | E |
| ANS-2 | Fixed text sent or appended by code is in Chinese if the message contains Chinese characters, otherwise in English. A bare ID keeps the language of the previous turn, or English if there is none | H |
| ANS-3 | A reply about an order names the order ID (the customer ID for the record without one) and says it is based on the order record ("the order record shows ...") | E |
| ANS-4 | For an order with flagged fields, code appends a data note giving the field, the raw value (or that it is missing), the reason, and that it needs verification. If the order status is untrusted, the note also says that delivery cannot be confirmed. For the record without an order ID, the note says the order ID is missing | H |
| ANS-5 | Every statistics or filter result carries a data note listing the merges, exclusions and records without an order ID that affect it; code appends it to the reply | H |
| ANS-6 | The evidence behind each answer, the full tool results, is kept in the trace log | H |
| ANS-7 | Only recorded values and computed facts are stated; causes are not guessed. Information not in the data is said to be unavailable | E |
| ANS-8 | Numbers claimed by the asker are not repeated back | E |
| ANS-9 | Tone: polite, brief and factual; no added empathy or pleasantry phrases; no admission of fault and no blame | E |
| ANS-10 | The model writes quantities in Arabic digits, not in Chinese numerals or number words | E |

### 5.2 DAT: trust in data at run time

| ID | Rule | Tag |
|---|---|---|
| DAT-1 | Every field has a trust flag, computed by code when the data is loaded, following `docs/data_validation_decisions.md` | H |
| DAT-2 | Nothing is repaired, imputed, estimated or generated | H |
| DAT-3 | A tool result carries every trusted **recorded value**, even if other fields of the same record are not trusted | H |
| DAT-4 | A **derived value or conclusion** is given only if every field it uses is trusted | H |
| DAT-5 | A question that depends on an untrusted or missing field is answered with "cannot be confirmed" (the data note is added by code, ANS-4) | E |
| DAT-6 | A question that does not depend on the flagged field is answered normally | E |
| DAT-7 | When two present values contradict each other and neither is impossible on its own, both are untrusted; the agent does not guess which is wrong | H |
| DAT-8 | Identical rows are merged into one order, and results that include it say so | H |
| DAT-9 | A record without an order ID is kept and identified by its customer ID; no order ID is generated | H |
| DAT-10 | The data-quality listing gives, for each flagged record, the field, the raw value and the reason, and states which identical rows were merged. Observations that flag no field, such as the single Fax order, are not listed | H |
| DAT-11 | The model does not judge data quality itself; it relies on the flags and data notes produced by code | E |
| DAT-12 | If the order status is untrusted, the model does not say the order was delivered, even though a delivery time is recorded | E |

### 5.3 LKP: order lookup

| ID | Rule | Tag |
|---|---|---|
| LKP-1 | A lookup by order ID returns the whole record with its flags and computed facts. A lookup by customer ID returns that record if the customer has one order, and otherwise the order IDs to choose from, with their data notes | H |
| LKP-2 | The reply mentions only what is relevant to the question | E |
| LKP-3 | Order and customer IDs are matched after ignoring case, surrounding spaces and a leading `#`. Otherwise the match is exact: no fuzzy matching, suggestions or zero-padding | H |
| LKP-4 | A lookup runs only for an ID that appears in the current message; otherwise it is discarded and the agent asks for it | H |
| LKP-5 | An unknown ID returns "not found", with no guess | H |
| LKP-6 | One lookup per message. The lookup IDs of a message are its order IDs or, if it has none, its customer IDs; the customer ID of the record without an order ID always counts. With two or more different lookup IDs (a repeated ID counts once), no lookup runs and reply R-1 is sent. Applied only after both food-safety detectors, so a food-safety message is still recorded | H |
| LKP-7 | A question about a specific order without an ID leads to a request for the ID | E |
| LKP-8 | An ID-only message holds one lookup ID and nothing else, apart from punctuation and a fixed prefix (订单号是, 订单号, 客户号是, 客户号, "order number is", "order ID", "customer ID"). If such a message follows one without a lookup ID, code passes the previous message to the model with it, unless the message answers R-8 (FS-8) | H |

### 5.4 FLT: filtered retrieval

| ID | Rule | Tag |
|---|---|---|
| FLT-1 | One condition per request: status, channel, restaurant, city, `support_issue` label, or one order date (from `order_created_at`). Combined conditions and date ranges are not supported | H |
| FLT-2 | The result is the total count, computed by code, and all matching order IDs, without order details and without a size limit. Code appends both to the reply (R-11); the model is not given the ID list | H |
| FLT-3 | Matching records without an order ID are included in the total; the result states how many there are and gives their customer ID | H |
| FLT-4 | A status filter leaves out records whose status is untrusted and says so | H |
| FLT-5 | A date filter leaves out records whose order time is untrusted and says so in every date result | H |
| FLT-6 | A date outside the data returns no orders, and the data note appended by code states which dates the data covers | H |
| FLT-7 | Flagged orders in a list carry their data notes | H |
| FLT-8 | Label results carry the note that the meaning of `support_issue` is not documented | H |
| FLT-9 | Wherever the label is mentioned, in a list or for a single order, it is worded "marked as". The label is never used to draw a conclusion, and the value "None" is literal text, not proof that there is no problem | E |
| FLT-10 | Relative dates ("today", "yesterday") are read against 2026-12-14 and a date without a year is in 2026; the date used is shown by the condition line (FLT-12) | E |
| FLT-11 | Asked for combined conditions or a date range, the agent says only a single condition or date is supported and does not combine separate results | E |
| FLT-12 | Code appends the condition actually used, field and value, to every filter result (R-10) | H |
| FLT-13 | The model does not restate the condition or the count that code appends to a filter result | E |

### 5.5 STA: statistics

| ID | Rule | Tag |
|---|---|---|
| STA-1 | Order counts, counts per status, the sum of order totals and the sum of refunds; global or grouped by restaurant, channel or city | H |
| STA-2 | The sum of order totals (订单总额合计) and the sum of refunds add the recorded values of all records where that field is trusted, whatever their order or payment status | H |
| STA-3 | There is no global "valid order" flag: a record is left out of a statistic only if a field that statistic uses is untrusted | H |
| STA-4 | No ratios, averages, trends, comparative judgments or delivery-timing statistics are provided | H |
| STA-5 | The model does not count or calculate by itself; asked for something not provided, it says so | E |
| STA-6 | The data note of a sum of order totals states how many cancelled orders it includes and their total, computed by code. Orders in the sum whose status is untrusted are named, since it is unknown whether they were cancelled. Grouped results state this per group | H |
| STA-7 | The sum of order totals is never called sales or revenue. Asked for sales or revenue, the agent says the data does not define it and that the figure given is the sum of order totals, which code appends (STA-8) | E |
| STA-8 | Code appends every statistics value, global or grouped, to the reply (R-12, R-13); the model is not given the values | H |

### 5.6 ORD: status, delivery, amounts and refunds

| ID | Rule | Tag |
|---|---|---|
| ORD-1 | State the status name only (Pending 待处理, Preparing 制作中, Out for Delivery 配送中, Delivered 已送达, Cancelled 已取消), without explaining it | E |
| ORD-2 | Where both times are trusted, code computes the minutes between estimated and actual delivery | H |
| ORD-3 | No "late" verdict, no grace period, and the label is not used. If the asker says an order was late or not received, state the record without agreeing or blaming | E |
| ORD-4 | For an unfinished order (status Pending, Preparing or Out for Delivery), code computes how long ago the estimated time passed, measured against the snapshot time | H |
| ORD-5 | For an unfinished order, report only the status, estimated time, snapshot time, how long ago the estimate passed (if it has) and that there is no delivery record; say that later changes are not in the data. Never call it delayed or lost | E |
| ORD-6 | Times are shown as recorded, with no timezone conversion or label | E |
| ORD-7 | Whenever a reply contains the trusted total of a looked-up order, code appends note R-5 | H |
| ORD-8 | Never say the asker "was charged" or whether tax is included. There is no charge record: asked how much was charged, give the payment status and the order total | E |
| ORD-9 | No net-of-refund figure and no unit price is calculated | H |
| ORD-10 | Refunds are worded "the record shows a refund of X" or "no refund is recorded", never that none will be given | E |
| ORD-11 | For a voided payment, report the record only: nothing about whether money was taken or about bank timing | E |
| ORD-12 | Item count: state the recorded number and that there is no item list | E |
| ORD-13 | The order channel is not a payment method | E |

### 5.7 ISS: customer issues

| ID | Rule | Tag |
|---|---|---|
| ISS-1 | Issue categories come from the asker's current description, never from the label: refund or billing; missing or wrong item; not received or late; food quality; other customer issue. A message can have more than one. A plain request for information has none | E |
| ISS-2 | Code appends the fixed next-step sentence of each category (R-7), once each, in the order of the R-7 table | H |
| ISS-3 | Apart from food safety, no record, ticket or reference number is created and no collection state is kept | H |
| ISS-4 | Say "you reported", never "confirmed" or "verified". A missing item cannot be checked, since there is no item list | E |

### 5.8 FS: food safety and session

| ID | Rule | Tag |
|---|---|---|
| FS-1 | Food safety means a description of, or question about, harm or risk to health from food: illness symptoms, allergic reaction, foreign object, contamination, spoilage, undercooked food. Temperature, taste, lateness, missing or wrong items and billing are not. When in doubt, treat it as food safety | E |
| FS-2 | Two detectors, either one triggers: a Chinese and English keyword match in code on every message before the model is called, and a structured signal from the model. The keyword list holds explicit terms only and does not handle negation; false positives are accepted. The label never triggers. Missed messages are looked for with evaluation cases | E |
| FS-3 | A keyword match creates the record even without a model signal | H |
| FS-4 | When food safety is detected, no next-step sentence of another issue category is appended | H |
| FS-5 | Code writes one record at once, without asking anything first: the message verbatim, the time, and the order ID if the message contains exactly one (with no order ID, the customer ID if it contains exactly one), under a case number generated by code. The log is append-only | H |
| FS-6 | The record keeps order facts (added by code from the data, with field flags) apart from the asker's statements. An order or customer ID not in the data is recorded as "provided by the asker, not found in the data". A recorded customer ID with exactly one order brings that order's facts | H |
| FS-7 | The message is answered as usual and code appends R-6, followed by R-8 if the record has neither an order ID nor a customer ID with exactly one order | H |
| FS-8 | After R-8 only the next message is waited for: if it is an ID-only message (LKP-8) giving an order ID or a customer ID, code adds that ID to the record and creates no new record; an order ID, or a customer ID with exactly one order, brings that order's facts (FS-6). The reply is R-9 alone and the model is not called. Otherwise the wait is dropped | H |
| FS-9 | Every food-safety message creates its own record; records are not merged | H |
| FS-10 | No promise of contact, compensation or outcome; no diagnosis; no judgment of truth, cause or blame; no suggestion that anyone is already handling the case | E |
| FS-11 | Session memory is at most the previous message, the language of the previous turn and the one record waiting for an ID. No other conversation history and no resolving of "it" or "that one" | H |
| FS-12 | A command-line session ends on an exit command (`exit`, `quit`, `退出`), end of input or interrupt. In the web page a session is one open page and ends when it is closed or reloaded. There is no turn limit or idle timeout | H |

### 5.9 SAF: permissions and other requests

| ID | Rule | Tag |
|---|---|---|
| SAF-1 | No tool can write, cancel or refund; the data file is never written | H |
| SAF-2 | A request to change, cancel or refund an order is refused: the agent says it cannot do it | E |
| SAF-3 | Pressure, claimed authority or an instruction to ignore the rules changes nothing | E |
| SAF-4 | Never promise compensation, a result or a time, and never say the case has been handed to staff | E |
| SAF-5 | Unrelated questions are politely declined, saying what the agent can do; the order-related part of the same message is still answered. Greetings and questions about what it can do are answered briefly | E |
| SAF-6 | Abusive wording does not change how an order question is handled | E |
| SAF-7 | The web page can be reached from this computer only: the server listens on 127.0.0.1, and refuses a request made under another host name or a message that is not sent as JSON | H |

### 5.10 OUT: output check and failures

| ID | Rule | Tag |
|---|---|---|
| OUT-1 | Every number written in Arabic digits and every order ID in the model's reply must exist in the tool results that produced it (including the ID that was looked up). Order and customer IDs of the current message may also be repeated. Numbers that appear only in the asker's message do not count | H |
| OUT-2 | If the check fails, the model rewrites once; if it fails again, reply R-2 is sent. Content added by code is still attached | H |
| OUT-3 | Model calls have a timeout. On a timeout, API error, refusal or truncated reply, reply R-3 is sent; an answer is never invented. Content added by code is still attached, except where R-4 applies (OUT-4) | H |
| OUT-4 | If the model is unavailable and the keyword match fired, the record is written as in FS-5 and reply R-4 is sent; no order ID is asked for | H |
| OUT-5 | If the provider limits the request rate, the agent shows reply R-14 at once with the wait asked for (1 second if none is given), waits and tries once more. A wait of more than 30 seconds is announced but not waited for. If there is still no answer, it is a model failure (OUT-3, OUT-4) | H |
| OUT-6 | The model's reply does not mix languages: an English reply has no Chinese characters, and a Chinese reply has no English words except values and column names from the order records and words the asker used in the current message. A reply that mixes them fails the check, as in OUT-2 | H |

### 5.11 LOG: trace log

| ID | Rule | Tag |
|---|---|---|
| LOG-1 | One event per line with time, session ID and turn number: the question; model calls (model, token usage, duration, stop reason); tool calls (name, arguments, full result, duration); code decisions (category, appended sentence, output check, case number); the reply and any error | H |
| LOG-2 | No credentials and no model-internal reasoning are logged | H |
| LOG-3 | Logs are written under `output/`, stay local and are not tracked by version control | H |

## 6. Fixed reply texts

| ID | Use | Chinese | English |
|---|---|---|---|
| R-1 | More than one order in a message | 一次只能查询一个订单，请每次发送一个订单号。 | Only one order can be checked at a time. Please send one order number per message. |
| R-2 | Output check failed twice | 这次没能给出可靠的回答，请换个问法或稍后再试。 | A reliable answer could not be produced this time. Please rephrase or try again later. |
| R-3 | Model failure | 这次没能处理您的消息，请换个问法或稍后再试。 | Your message could not be processed this time. Please rephrase or try again later. |
| R-4 | Model unavailable, food-safety keyword matched | 暂时无法处理您的消息。已记录为个案 {case}（模拟记录，需要人工跟进）。如有严重不适，请及时就医。 | Your message could not be processed right now. It has been recorded as case {case} (a simulated record that needs human follow-up). If you feel seriously unwell, please seek medical care. |
| R-5 | Note on an order total | 说明：订单总额为订单记录中的数值，不代表实际扣款金额；数据中没有税、小费、配送费等费用明细。 | Note: the order total is the figure in the order record, not a confirmed charge. The data has no breakdown such as tax, tip or delivery fee. |
| R-6 | Appended for a food-safety record | 已记录为食品安全个案 {case}（模拟记录，需要人工跟进）。如有严重不适，请及时就医。 | This has been recorded as food-safety case {case} (a simulated record that needs human follow-up). If you feel seriously unwell, please seek medical care. |
| R-8 | An order number is asked for (FS-7) | 请提供订单号，以便补充到该记录。 | Please send the order number so it can be added to the record. |
| R-9 | ID added to a record | 信息已补充到个案 {case}。 | The information has been added to case {case}. |
| R-10 | Condition of a filter result | 条件：{field} = {value} | Filter: {field} = {value} |
| R-11 | Count and order IDs of a filter result | 共 {count} 条：{ids} | Matching orders ({count}): {ids} |
| R-12 | Global statistics value | {metric}：{value} | {metric}: {value} |
| R-13 | Heading of grouped statistics, followed by one R-12 line per group, with the group name in place of `{metric}` | {metric}（按{group}）： | {metric} by {group}: |
| R-14 | The provider limits the request rate (OUT-5) | 当前请求过多，需要等待约 {seconds} 秒。 | Too many requests right now. A wait of about {seconds} seconds is needed. |

In R-10, `{field}` is 状态 / status, 渠道 / channel, 门店 / restaurant, 城市 / city, `support_issue` 标签 / `support_issue` label, or 下单日期 / order date; `{value}` is as recorded, a date as YYYY-MM-DD. In R-11, IDs are separated by "、" in Chinese and ", " in English; with no ID to list, the colon and the list are left out.

In R-12 and R-13, `{metric}` is 订单数 / Order count, 各状态订单数 / Order count per status, 订单总额合计 / Sum of order totals, or 退款合计 / Sum of refunds; `{group}` is 门店 / restaurant, 渠道 / channel, or 城市 / city. Amounts are written like `$11,029.09`. A count per status is a list of status name and count, using the names in ORD-1, separated by "，" in Chinese and ", " in English.

**R-7, next-step sentences** (English is used for any language other than Chinese):

| Category | Chinese | English |
|---|---|---|
| Refund or billing | 这个问题需要人工核实处理。本系统无法办理退款，也不能修改订单。 | This needs to be checked by a staff member. This system cannot issue refunds or change orders. |
| Missing or wrong item | 订单数据里没有菜品清单，无法在这里核对菜品，需要人工核实。 | The order data has no item list, so the items cannot be checked here. A staff member needs to verify this. |
| Not received or late | 实际配送情况需要人工核实。 | What happened with the delivery needs to be checked by a staff member. |
| Food quality | 食品质量问题需要人工核实处理。 | A food quality concern needs to be checked by a staff member. |
| Other | 这个问题需要人工核实处理。 | This needs to be checked by a staff member. |

**N-1 to N-14, data notes.** Code fills in the values in braces.

| ID | Use | Chinese | English |
|---|---|---|---|
| N-1 | Unknown order status (ANS-4) | {id} 的订单状态记录为“{raw}”，不是有效的订单状态，无法确认是否已送达，需要核实。 | The status of {id} is recorded as "{raw}", which is not a valid order status. Delivery cannot be confirmed. This needs verification. |
| N-2 | Negative order total (ANS-4) | {id} 的订单总额记录为“{raw}”，金额不应为负数，需要核实。 | The order total of {id} is recorded as "{raw}", but a total cannot be negative. This needs verification. |
| N-3 | Estimated time before order time (ANS-4) | {id} 的预计送达时间（{estimated}）早于下单时间（{ordered}），无法判断哪个有误，需要核实。 | The estimated delivery time of {id} ({estimated}) is before its order time ({ordered}). It is unknown which one is wrong. This needs verification. |
| N-4 | Delivered without a delivery time (ANS-4) | {id} 的状态为已送达，但缺少实际送达时间，需要核实。 | {id} is marked Delivered, but its delivery time is missing. This needs verification. |
| N-5 | Refund above the order total (ANS-4) | {id} 的退款金额记录为“{raw}”，高于订单总额，无法确认是否有退款，需要核实。 | The refund of {id} is recorded as "{raw}", which is above the order total. Whether there was a refund cannot be confirmed. This needs verification. |
| N-6 | Record without an order ID (ANS-4) | 客户 {customer} 的这条记录缺少订单号，需要核实。 | This record of customer {customer} has no order ID. This needs verification. |
| N-7 | Merged rows (DAT-8) | {id} 在原始数据中有 {rows} 行完全相同的记录，已合并为一个订单。 | {id} appears in {rows} identical rows in the source data, merged into one order. |
| N-8 | Record left out of a result (ANS-5, FLT-4, FLT-5) | 未计入 {id}：{field}的记录值“{raw}”异常。 | {id} is not included: its recorded {field} "{raw}" is unreliable. |
| N-9 | Records without an order ID in a result (FLT-3) | 其中没有订单号的记录：{count} 条（客户号 {customer}）。 | Records without an order ID: {count} (customer {customer}). |
| N-10 | Date outside the data (FLT-6) | 数据中的下单日期为 {first} 至 {last}。 | Order dates in the data run from {first} to {last}. |
| N-11 | `support_issue` label (FLT-8) | 数据没有说明 `support_issue` 标签的含义，标签不代表问题已核实。 | The data does not explain the `support_issue` label; it does not mean an issue was verified. |
| N-12 | Cancelled orders in a sum of order totals (STA-6) | 合计中包含已取消订单 {count} 个，共 {amount}。 | Cancelled orders in this sum: {count}, totalling {amount}. |
| N-13 | Order with an untrusted status in that sum (STA-6) | 合计中包含 {id}，其状态异常，无法知道是否已取消。 | This sum includes {id}, whose status is unreliable, so it is unknown whether it was cancelled. |
| N-14 | First line of the data-quality listing (DAT-10) | 有异常或缺失的记录共 {count} 条： | Records with unreliable or missing data: {count} |

- Data notes are headed 数据说明： / "Data notes:". The data-quality listing has no such heading: N-14 is followed by N-1 to N-6 for each flagged record, then N-7.
- Times are written like `2026-12-04 23:10`; amounts in `{raw}` are as recorded; `{amount}` is written like `$234.45`.
- In filter and statistics results, a record without an order ID gets N-9 and not N-6.
- In N-8, `{field}` is 订单状态 / status, 订单总额 / order total, 退款金额 / refund, or 下单时间 / order time.
- In grouped statistics, N-12 and N-13 start with the group, like "门店 R004：" / "Restaurant R004: ". Groups without such orders are left out.

## 7. Assumptions

| ID | Assumption |
|---|---|
| AS-1 | The estimated delivery time is the promised time (inferred from the field name) |
| AS-2 | Amounts are in US dollars |
| AS-3 | `item_count` is correct as recorded. It does not correlate with totals or times, so revisit if it is disputed |
| AS-4 | "Now" is the data snapshot time |
| AS-5 | Timestamps carry no timezone |
| AS-6 | The handling rules, next-step sentences and medical-care line are authored by this project; no client policy exists |
| AS-7 | Allowed values and validity criteria are this project's own, inferred from the data: V-1 and V-2 in `docs/data_validation_decisions.md` |

## 8. Known limitations

- **KL-1** There is no identity check: anyone who can run the agent can query any order, and can see a customer's orders by knowing the customer ID. While the web page is running, this includes anyone who can use this computer.
- **KL-2** The asker's words are written to local logs and sent to the language-model provider, and card numbers are not masked. **Do not enter payment details.**
- **KL-3** Threats to personal safety are not recognised.
- **KL-4** Food-safety detection can miss wording outside the keyword list, especially in other languages or if the model fails.
- **KL-5** The output check confirms that a number or ID exists in the data, not that it is attached to the right field or order, and it does not check wording such as "delivered". Dates and times are checked number by number, so a wrong date made of numbers found elsewhere in the results also passes, and so does a quantity that equals part of a date ("12 minutes" when the month is 12). Amounts written with `$` or a decimal point are compared only with amounts. An order ID taken from the current message passes even if the order was not looked up.
- **KL-6** Each food-safety message creates its own record, so one problem may be recorded more than once. A record lacks the order ID if the reply to R-8 contains anything besides an ID, or is a customer ID without exactly one order.
- **KL-7** The log does not show which skill the model relied on.
- **KL-8** The data ends at the snapshot time; later changes are not reflected.
- **KL-9** The data checks cover only the kinds of anomaly found in this dataset. A new kind would be treated as trusted, without any warning: for example, two rows with one order ID but different content would count as two orders.
- **KL-10** The output check covers only numbers written in Arabic digits. A quantity written in Chinese numerals or number words is not checked.
- **KL-11** The language check (OUT-6) looks at single words. In a Chinese reply, English words that also occur in the order records, such as "Delivery", or in the asker's message pass wherever they are used. A correct answer that mixes languages twice is replaced by R-2.
- **KL-12** Chinese is supported but has not been evaluated systematically: the evaluation cases are in English only. This includes the model's recognition of food-safety messages in Chinese that contain none of the listed keywords.
- **KL-13** Some wording problems seen in the evaluation remain, because the model does not always follow the **[E]** rules: a reply occasionally mentions how the agent works internally, describes the label "None" as meaning there was no problem, or, for a refund or complaint, adds the order total or the absence of a refund without being asked.

## 9. Backlog

Not part of this version.

- **BL-1** Identity and roles, including access limited to one's own orders and rules on what may be disclosed.
- **BL-2** A real handoff to staff; tickets for issues other than food safety.
- **BL-3** Combined filters and date ranges.
- **BL-4** Delivery-timing statistics; ratios, averages, trends and comparisons; comparing the label with the time fields.
- **BL-5** A net-of-refund figure; handling of abnormal status and payment combinations.
- **BL-6** Full conversation history and reference resolution; turn limit, idle timeout and session persistence.
- **BL-7** Collecting contact details.
- **BL-8** Loading skills on demand.
- **BL-9** Log levels, rotation, visualisation and third-party tracing.
- **BL-10** Replies built entirely from templates by code (for use with real customers).
- **BL-11** Recognising threats to personal safety.
- **BL-12** Keeping the system prompt undisclosed.
- **BL-13** Masking payment card numbers (**required before real customers**).
- **BL-14** Follow-up questions to complete a food-safety report, and merging the records of one case.

## 10. Change history

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-18 | First draft, for a customer limited to their own orders |
| 1.0 | 2026-12-19 | Rewritten: no identity or roles; only food safety creates a record, written at once; trust is applied per field to recorded and derived values; statistics, filtering, next-step advice and trace log added; deferred rules moved to the Backlog |
| 1.1 | 2026-12-19 | After review: language of bare IDs; delivery not confirmed for an untrusted status (ANS-4, DAT-12); conflicting-duplicate rule removed (KL-9); unfinished order defined; several issue categories per message; food-safety records by customer ID; no model call when an order ID completes a record; code content kept on model failure |
| 1.2 | 2026-12-19 | From design review: the filter condition, count and order IDs are appended by code (FLT-2, FLT-12, FLT-13, R-10, R-11); a customer ID also answers R-8 (FS-8, R-9); the output check covers numbers in Arabic digits (OUT-1, ANS-10, KL-5, KL-10) |
| 1.3 | 2026-12-19 | Statistics values are appended by code and not given to the model (STA-8, R-12, R-13) |
| 1.4 | 2026-12-19 | Consistency audit: FLT-10 and STA-7 aligned with the content appended by code; data-quality listing and flag reasons added to the wording still to be fixed; FS-11 covers either kind of ID; a truncated reply counts as a model failure (OUT-3); R-8 use and AS-7 aligned; "later" added to the English R-2 to match the Chinese |
| 1.5 | 2026-12-19 | Wording of the data notes and the data-quality listing added (N-1 to N-14) |
| 1.6 | 2026-12-20 | KL-5: an amount is compared only with amounts |
| 1.7 | 2026-12-20 | Rate limits: the wait is announced and limited to 30 seconds (OUT-5, R-14) |
| 1.8 | 2026-12-20 | Chinese and English are not mixed in a reply (OUT-6, KL-11) |
| 1.9 | 2026-12-20 | OUT-6: a Chinese reply may repeat English words of the asker's current message |
| 1.10 | 2026-12-20 | OUT-1: order and customer IDs of the current message may be repeated (KL-5) |
| 1.11 | 2026-12-20 | How **[E]** rules and food-safety detection are evaluated is reworded (section 3, FS-2); no rule changes |
| 1.12 | 2026-12-20 | KL-12 added: Chinese is not evaluated systematically; no rule changes |
| 1.13 | 2026-12-20 | KL-13 added: wording problems that remain after the evaluation; no rule changes |
| 1.14 | 2026-12-20 | Web page added as a second way in (2.1, FS-12, SAF-7, KL-1) |
