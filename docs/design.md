# Design: Restaurant Customer Support Agent

**Version:** 1.13 (approved) · **Date:** 2026-12-20

This document states **how** the agent is built. What it must and must not do is defined in `docs/requirements.md` and referred to here by rule ID. Data trust decisions are in `docs/data_validation_decisions.md`; the order of work is in `plan.md`.

## 1. Overview

A Python program used from the command line or from a local web page. It loads the order data once, sends each message to a language model that can call a small set of tools, none of which can change an order, checks the model's reply, and appends the content that must be exact.

Two ideas shape the design:

1. **Code writes whatever has to be exact.** Order ID lists, filter conditions, statistics values, data notes, fixed sentences and case numbers never pass through the model.
2. **A tool result has two parts.** The *model view* goes to the model. The *notes* go to code, which renders them and appends them to the reply.

The only third-party dependency is the model provider's SDK (Anthropic). Everything else uses the standard library.

## 2. Modules

| Module | Responsibility | Main interface | Requirements |
|---|---|---|---|
| `support_agent/data.py` | Load the CSV read-only, merge identical rows, set trust flags | `load(path) -> Dataset` | DAT-1 to DAT-4, DAT-7 to DAT-9 |
| `support_agent/lookup.py` | Find IDs in a message; look up one order or customer | `extract_ids(text)`, `id_only(text) -> id or None`, `lookup_ids(dataset, text)`, `lookup(dataset, id) -> ToolResult` | FR-1, LKP, ORD-2, ORD-4 |
| `support_agent/filters.py` | One-condition retrieval | `filter_orders(dataset, field, value) -> ToolResult` | FR-2, FLT |
| `support_agent/stats.py` | Counts and sums | `statistics(dataset, metric, group_by) -> ToolResult` | FR-3, STA |
| `support_agent/quality.py` | Data-quality listing | `list_issues(dataset) -> ToolResult` | FR-4, DAT-10 |
| `support_agent/guard.py` | Output check; decide whether the amount note applies | `check(reply, views, message) -> list of unsupported values`, `mixed_language(reply, lang, allowed) -> list of words`, `needs_amount_note(reply, totals)` | OUT-1, OUT-6, ORD-7, SAF-1 |
| `support_agent/escalation.py` | Keyword match; append-only food-safety log | `keyword_match(text)`, `record(...) -> case, needs_id`, `supplement(dataset, case, message, ...)` | FR-5, FS |
| `support_agent/advice.py` | Next step for each issue category | `next_steps(categories) -> ToolResult` | FR-6, ISS-2, ISS-3 |
| `support_agent/texts.py` | Detect the language; every fixed text and note in Chinese and English | `language(message, previous)`, `render(note, lang)`, `reply(name, lang, ...)` | ANS-2, ANS-4, ANS-5 |
| `support_agent/trace.py` | Append trace events; the one function that writes to a log | `event(session, turn, event_name, **data)` | FR-7, LOG |
| `support_agent/llm.py` | The only function that calls the model | `call(system, messages, tools, on_wait) -> ModelResponse` or `ModelFailure` | OUT-3, OUT-5 |
| `support_agent/tools.py` | Tool schemas; validate arguments and dispatch | `SCHEMAS`, `run(name, args, turn) -> ToolResult`, `record_food_safety(turn)` | FR-1 to FR-6, LKP-4 |
| `support_agent/agent.py` | One turn of the conversation; session state; load prompt and skills | `Agent.handle(message) -> reply` | FR-8, FS-11 |
| `support_agent/__main__.py` | Command-line loop | `python -m support_agent` | FS-12 |
| `support_agent/web.py`, `web.html` | Local web page; one `Agent` for each open page, one message at a time; a rate-limit notice is streamed before the reply | `python -m support_agent.web [port]` | FS-12, SAF-7, OUT-5 |
| `tools/validate_data.py` | Offline validation report | writes `docs/data_validation_report.md` | FR-9 |
| `tools/run_eval.py` | Run evaluation cases | writes the results to `output/eval/` | plan steps 4.1, 4.2 |

Dependencies point one way: `agent` uses `tools`, `guard`, `texts`, `llm`, `trace`, `escalation` and the ID functions of `lookup`; `tools` uses `lookup`, `filters`, `stats`, `quality`, `advice` and `escalation`; all data modules use `data`, and `escalation` writes through `trace`. Data modules never build sentences.

## 3. Data structures

```python
@dataclass(frozen=True)
class Flag:
    field: str      # column name
    raw: str        # value as in the file, "" if missing
    reason: str     # "missing", "unknown_status", "negative_total",
                    # "refund_above_total" or "estimate_before_order"

@dataclass(frozen=True)
class Record:
    values: dict[str, str]     # the 14 columns as read, never changed
    flags: dict[str, Flag]     # by field name; a field without a flag is trusted
    merged_rows: int = 1       # 2 for the merged duplicate

    def trusted(self, field) -> str | None: ...   # None if flagged

@dataclass(frozen=True)
class Dataset:
    records: tuple[Record, ...]
    by_order_id: dict[str, Record]
    by_customer_id: dict[str, tuple[Record, ...]]
    date_coverage: tuple[date, date]   # from trusted order times

@dataclass
class ToolResult:
    view: dict        # sent to the model
    notes: list[Note] # rendered by texts.py and appended by code

@dataclass(frozen=True)
class Note:
    kind: str         # flagged_record, merged, excluded, no_id_record, date_coverage,
                      # label_meaning, cancelled_in_sum, unknown_status_in_sum,
                      # condition, id_list, stat_values, issue_listing, next_step,
                      # amount_note
    params: dict
```

- "Now" is a constant, `SNAPSHOT = 2026-12-14 18:50`. A test checks that it equals the latest trusted recorded time.
- Amounts are `Decimal`. In a model view they are strings with two decimals (`"150.59"`).
- Times in a model view are `2026-12-13 05:27`. Durations are already converted (`{"days": 3, "hours": 2, "minutes": 5}`), so the model has nothing to convert. For an unfinished order the facts also include the snapshot time (ORD-5).
- A flagged value never appears in a model view. The view lists the field name under `unavailable_fields`; the raw value and the reason reach the reply only through notes.

## 4. Tools

All tools are read-only except `report_food_safety`, which only appends to its log. No tool can change an order (SAF-1). A request with invalid arguments returns `{"error": ..., "allowed": [...]}` to the model. An unexpected exception is logged and handled as a model failure (OUT-3).

| Tool | File | Input | Model view | Notes for code | Failure behaviour |
|---|---|---|---|---|---|
| `lookup_order` | `lookup.py` | `id` | One record: trusted values, `unavailable_fields`, computed facts. Or `choose` with order IDs. | Data note if flagged; merge note | `not_found`, with the ID that was looked up; `rejected` if the ID is not one of this message's lookup IDs (LKP-4) or there are several (LKP-6) |
| `filter_orders` | `filters.py` | `field`: status, channel, restaurant, city, label or date; `value` | `field`, `value`, `count`. **No ID list.** | Condition, ID list, exclusions, records without ID, merge, label meaning, date coverage, data notes of flagged orders | Unknown value: allowed values returned. Bad date: format returned |
| `get_statistics` | `stats.py` | `metric`: order_count, status_counts, total_sum or refund_sum; `group_by`: none, restaurant, channel or city | `metric`, `group_by`. **No values.** | Values (R-12, R-13), exclusions, merge, records without ID; cancelled portion for `total_sum` (STA-6) | Unknown metric or group: allowed values returned |
| `list_data_issues` | `quality.py` | none | Number of flagged records and of merges | The full listing (DAT-10) | — |
| `get_next_step` | `advice.py` | `categories`: refund_or_billing, missing_or_wrong_item, not_received_or_late, food_quality, other | `{"next_step_added": true}` | Next-step sentences (R-7) | Unknown category: allowed values returned |
| `report_food_safety` | `escalation.py` | none | `{"recorded": true}`, **no case number** | None: the case number is kept in the turn, and `agent` appends R-6, and R-8 if needed | If the log cannot be written, the turn fails with R-3 and the error is logged |

`filter_orders` ignores case and surrounding spaces in `value`; otherwise the match is exact. Order IDs are listed in the order of the source file.

`get_statistics` takes one metric per call so that the data note only mentions exclusions that affect what was asked. Groups are sorted by name, and a status with no orders is listed with 0.

## 5. Flow of one turn

1. **Exit command** (`exit`, `quit`, `退出`), end of input or interrupt ends the session (FS-12). In the web page a session is one open page; steps 2 to 12 are the same.
2. Log the question. `texts.language` decides the language once for this turn.
3. `lookup.lookup_ids` and `lookup.id_only` read the message.
4. **Waiting record** (R-8 was sent last turn): if the message is ID-only, add it to that record, reply R-9 and end the turn without calling the model. Otherwise drop the wait.
5. **Keyword match.** If it fires, write the food-safety record now, with the same function the tool uses (`tools.record_food_safety`).
6. **Build the model input:** system prompt and skills, the message, and the reply language. If the message is ID-only and the previous message had no lookup ID, the previous message is included (LKP-8).
7. **Model loop:** run requested tools, return their views, collect their notes; stop at a text reply. If the provider limits the rate, R-14 is shown while the turn is still running (OUT-5). At most 5 rounds, after which the turn counts as a model failure. One message gives at most one food-safety record: if step 5 already wrote it, `report_food_safety` adds nothing.
8. **Model failure** (timeout, API error, refusal, truncated reply): if the keyword matched, reply R-4 alone; otherwise R-3, followed by everything code has already collected.
9. **Several lookup IDs:** the body is R-1. Tool notes are dropped; next-step sentences and food-safety lines are kept.
10. Otherwise **output check** on the model's text. If it fails, the model is told which values are unsupported or which words are in the wrong language, and rewrites once; if it fails again the body is R-2.
11. **Assemble** the reply: body, filter lines (R-10, R-11) or statistics lines (R-12, R-13), data notes or listing, amount note (R-5), next-step sentences (R-7, omitted if food safety was detected), food-safety lines (R-6, then R-8).
12. Update the session state and log the reply.

## 6. Output check

1. Take order, customer and restaurant IDs (`T`, `C` or `R` followed by digits) out of the model's text. Each must appear in a model view of this turn; order and customer IDs may also come from the current message.
2. Take every remaining digit string, remove thousands separators and compare it as a number with those found in the model views. `1,234.50` matches `1234.5`, and `19.90` matches `19.9`.
3. An amount, meaning a number written with `$` or a decimal point, is compared only with the amounts in the model views, which are the only values written with decimals there. `$29.00` is therefore not supported by a difference of 29 minutes, nor `12.00` by the month in `2026-12-02`.
4. Dates and times are not parsed: their parts are compared as separate numbers.

5. Language (OUT-6): an English reply must have no Chinese characters. In a Chinese reply, every English word of two or more letters must occur in the values or column names of the order records, or in the current message.

With no tool call there are no model views, so any number in the reply is unsupported, and any ID that is not in the message. The system prompt asks for no numbered lists, so that list markers are not taken for data. Text appended by code is not checked. Limits: KL-5, KL-10 and KL-11.

## 7. Session state

```python
@dataclass
class Session:
    session_id: str
    turn: int = 0                      # for logging
    previous_message: str | None = None
    previous_language: str | None = None
    waiting_case: str | None = None    # record waiting for its ID
```

Nothing else carries over (FS-11). The model receives no conversation history.

**ID matching** (LKP-3). IDs are upper-cased and a leading `#` removed. A token of `T` or `C` followed by digits is treated as an ID even if it is not in the data, so that a wrong ID is answered with "not found". The customer ID of the record without an order ID always counts as a lookup ID (LKP-6).

**Language.** `texts.language` applies ANS-2 to the message and the previous language.

## 8. Logs

Both files are under `output/`, one JSON object per line, opened for appending only. Times are the real clock.

**`output/escalations.jsonl`**

```json
{"type": "record", "case": "CASE-3f9a1c2b", "time": "...", "session": "...", "turn": 2,
 "asker": {"message": "...", "previous_message": null, "order_id": "T10001", "customer_id": null},
 "data": {"values": {}, "flags": {}}}
{"type": "supplement", "case": "CASE-3f9a1c2b", "time": "...", "session": "...", "turn": 3,
 "asker": {"message": "T10001", "order_id": "T10001", "customer_id": null}, "data": {}}
```

`asker` holds what the person said; `data` holds facts added by code, or the string "provided by the asker, not found in the data", or `null`. `previous_message` is filled when it was passed to the model with this one.

**`output/trace.jsonl`**: every line has `time`, `session`, `turn` and `event`.

| Event | Fields |
|---|---|
| `question` | text |
| `model_call` | model, input and output tokens, duration, stop reason |
| `tool_call` | name, arguments, view, notes, duration |
| `decision` | kind (food safety, category, several IDs, output check, appended text, ID added to a case, rate limit) and detail |
| `reply` | text |
| `error` | type and message |

Credentials, request headers and model-internal reasoning are never written (LOG-2).

## 9. Model, prompt and skills

- `llm.py` holds the model ID (Haiku 5.5 tier), a 30-second timeout and one retry, 1 second later, after a timeout, connection or server error. After a rate limit it waits as long as the provider asks, up to 30 seconds (OUT-5). The SDK's own retries are turned off, because they would wait without a limit and without telling the asker. Effort is `medium`, and `max_tokens` is 16,000, a limit that also covers the model's thinking; both are reviewed with the evaluation results. The API key is read from an environment variable; without it no request is sent and the call is a model failure.
- At startup `agent.py` reads `support_agent/prompt.txt`, `support_agent/skills/food-safety.md` and `support_agent/skills/issue-handling.md` and joins them into the system prompt. For Chinese replies, `support_agent/chinese.txt` is added with the Chinese terms to use; the other files hold no Chinese, so that in an English turn the model is given none. A missing file stops the program.
- The prompt and skills cover the **[E]** rules. They do not repeat limits enforced in code or the fixed sentences.

| Code decides | The model decides |
|---|---|
| Field trust, all computation, what may be looked up | What the message is asking and which tool to call |
| ID lists, conditions, statistics values, data notes, fixed sentences, case numbers | How to word the answer around the tool results |
| Keyword food-safety detection, output check, logging | Issue categories; food safety that keywords miss |

The model's decisions are **[E]**: they are measured by evaluation, not guaranteed.

## 10. Test strategy

- **Unit tests** use `unittest` from the standard library: `.venv/bin/python -m unittest`.
- **Independent reference:** `tests/reference.py` computes expected values directly from the CSV with the `csv` module and does not import the package.
- **Model stub:** tests of `tools.py`, `llm.py` and `agent.py` replace the model call with scripted responses, so they are repeatable and cost nothing.
- **Raw data:** the file's checksum is compared before and after the whole suite.
- **[E] rules** are covered by `tests/eval_cases.json`, run against the real model by `tools/run_eval.py`.

## 11. Traceability of [H] rules

| Rule | Module | Test |
|---|---|---|
| ANS-2 | `texts` | `test_texts.test_language_of_fixed_text` |
| ANS-4 | `texts`, `lookup` | `test_lookup.test_flagged_order_has_full_data_note` |
| ANS-5 | `filters`, `stats` | `test_filters.test_data_note_lists_merges_and_exclusions`, `test_stats.test_data_note_lists_merges_and_exclusions` |
| ANS-6 | `trace`, `agent` | `test_agent.test_trace_holds_full_tool_results` |
| DAT-1 | `data` | `test_data.test_flags_match_documented_set` |
| DAT-2 | `data` | `test_data.test_values_equal_raw_file` |
| DAT-3 | `lookup` | `test_lookup.test_trusted_values_all_returned` |
| DAT-4 | `lookup` | `test_lookup.test_no_fact_from_untrusted_field` |
| DAT-7 | `data` | `test_data.test_contradicting_times_both_untrusted` |
| DAT-8 | `data`, `filters` | `test_data.test_identical_rows_merged`, `test_filters.test_merge_note` |
| DAT-9 | `data`, `lookup` | `test_lookup.test_record_without_order_id` |
| DAT-10 | `quality` | `test_quality.test_listing_is_exact` |
| LKP-1 | `lookup` | `test_lookup.test_by_order_and_customer_id` |
| LKP-3 | `lookup` | `test_lookup.test_id_normalisation_and_near_misses` |
| LKP-4 | `tools` | `test_llm.test_id_not_in_message_is_discarded` |
| LKP-5 | `lookup` | `test_lookup.test_unknown_id_not_found` |
| LKP-6 | `tools`, `agent` | `test_agent.test_two_ids_get_r1_and_food_safety_still_recorded` |
| LKP-8 | `lookup`, `agent` | `test_agent.test_bare_id_after_question` |
| FLT-1 | `filters` | `test_filters.test_single_condition_only` |
| FLT-2 | `filters`, `agent` | `test_filters.test_count_and_ids_match_reference`, `test_agent.test_id_list_appended_and_not_in_view` |
| FLT-3 | `filters` | `test_filters.test_record_without_id_counted_and_named` |
| FLT-4 | `filters` | `test_filters.test_status_filter_excludes_untrusted` |
| FLT-5 | `filters` | `test_filters.test_date_filter_excludes_untrusted` |
| FLT-6 | `filters` | `test_filters.test_date_outside_coverage` |
| FLT-7 | `filters` | `test_filters.test_flagged_orders_carry_notes` |
| FLT-8 | `filters` | `test_filters.test_label_note` |
| FLT-12 | `filters`, `agent` | `test_agent.test_condition_line_appended` |
| STA-1 | `stats` | `test_stats.test_all_metrics_and_groups_match_reference` |
| STA-2 | `stats` | `test_stats.test_sums_include_every_status` |
| STA-3 | `stats` | `test_stats.test_exclusion_only_for_fields_used` |
| STA-4 | `stats`, `tools` | `test_stats.test_only_listed_metrics_exist` |
| STA-6 | `stats` | `test_stats.test_cancelled_portion_per_group` |
| STA-8 | `stats`, `agent` | `test_agent.test_statistics_values_appended_and_not_in_view` |
| ORD-2 | `lookup` | `test_lookup.test_delivery_minutes` |
| ORD-4 | `lookup` | `test_lookup.test_time_since_estimate` |
| ORD-7 | `guard` | `test_guard.test_amount_note` |
| ORD-9 | `lookup`, `stats` | `test_lookup.test_no_net_or_unit_price` |
| ISS-2 | `advice` | `test_advice.test_sentences_once_in_table_order` |
| ISS-3 | `advice` | `test_advice.test_no_record_written` |
| FS-3 | `escalation`, `agent` | `test_agent.test_keyword_records_without_model_signal` |
| FS-4 | `agent` | `test_agent.test_no_next_step_with_food_safety` |
| FS-5 | `escalation` | `test_escalation.test_record_content_and_append_only` |
| FS-6 | `escalation` | `test_escalation.test_facts_kept_apart_from_statements` |
| FS-7 | `agent` | `test_agent.test_r6_and_r8_appended` |
| FS-8 | `agent` | `test_agent.test_order_or_customer_id_completes_record` |
| FS-9 | `escalation` | `test_escalation.test_two_messages_two_records` |
| FS-11 | `agent` | `test_agent.test_session_holds_only_listed_state` |
| FS-12 | `__main__`, `web` | `test_agent.test_exit_commands_eof_and_interrupt`, `test_web.test_each_page_is_its_own_conversation` |
| SAF-1 | `tools`, `data` | `test_guard.test_no_write_path_and_checksum_unchanged` |
| SAF-7 | `web` | `test_web.test_this_computer_only` |
| OUT-1 | `guard` | `test_guard.test_invented_values_rejected`, `test_guard.test_ids_of_the_message_may_be_repeated` |
| OUT-2 | `agent` | `test_agent.test_rewrite_once_then_r2` |
| OUT-3 | `llm`, `agent` | `test_llm.test_failures_reported_as_model_failure`, `test_agent.test_model_failure_gets_r3_and_keeps_code_content` |
| OUT-4 | `agent` | `test_agent.test_model_down_with_keyword_gets_r4` |
| OUT-5 | `llm`, `agent` | `test_llm.test_rate_limit_wait_is_announced_and_capped`, `test_agent.test_rate_limit_notice_is_shown_at_once` |
| OUT-6 | `guard`, `agent` | `test_guard.test_mixed_language_found`, `test_agent.test_mixed_language_is_rewritten_then_r2`, `test_agent.test_english_words_of_the_asker_may_be_repeated` |
| LOG-1 | `trace` | `test_trace.test_every_event_type` |
| LOG-2 | `trace` | `test_trace.test_no_credentials_or_reasoning` |
| LOG-3 | `trace`, `escalation` | `test_trace.test_logs_under_output_and_ignored` |
