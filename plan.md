# Development Plan: Restaurant Customer Support Agent

**Version:** 2.2 (2026-12-19) · **Living document:** updated whenever a step is completed or a technical decision is confirmed (see *Change history*).

## 1. How this plan is used

1. Work proceeds one step at a time, in order.
2. After each step the result is checked against that step's **Done when** and **Verify** entries, then reported in this form:
   - what was actually completed and what was not,
   - artifacts produced and where they are,
   - test and check results (only results that were actually run),
   - unresolved issues and open questions,
   - README status: updated if the step changed setup, usage, behaviour or known limitations; otherwise stated as unaffected.
   - Exclusion check: any new file that must not be published has been added to the local exclusions (verified with `git ls-files` once the repository exists).
3. **Review gate:** the next step starts only after the report is reviewed and confirmed.
   - At each gate, and whenever a fresh working session is advisable, the working state is saved so that work can resume without loss.
4. **No code is written until the Phase 1 documents (requirements and design) are reviewed and approved.**
5. Step status values: `Not started` · `In progress` · `Waiting for approval` · `Done` · `Done (draft)`.
6. Principles that apply to every step:
   - Raw data is never modified; the raw file's checksum is verified before and after any step that touches it.
   - What the agent must and must not do, including every fixed reply text, is defined only in `docs/requirements.md`; this plan refers to it by ID.
   - No over-engineering: nothing is added without a requirement or a confirmed rule behind it. Code stays as simple and efficient as the function allows.
   - Correctness is checked against answers computed independently from the raw CSV.

## 2. Target layout

```
raw_data/restaurant_orders.csv     original dataset, read-only
docs/                              requirements, design, data validation, evaluation
support_agent/                     the agent package (core modules, fixed texts, LLM layer, CLI, skills)
tools/                             data validation tool, evaluation runner
tests/                             unit tests, independent reference, evaluation cases
output/                            runtime output: escalation log and trace (not tracked)
.venv/                             local virtual environment (not tracked)
plan.md · README.md · .gitignore · requirements.txt (appears in step 3.1)
```

## 3. Phases and steps

### Phase 0 — Foundations

**0.1 Data inspection and validation decisions**
- **Do:** inspect the raw CSV, decide which fields are trusted, record the decisions and their reasons.
- **Where:** `docs/data_validation_decisions.md`
- **Output:** that document (draft v0.2).
- **Done when:** every record-level decision has a stated reason; the trust standard is written down.
- **Verify:** the figures quoted in the document are re-computed by the validation tool in step 2.1; on a mismatch, the cause is first traced against the raw CSV, and whichever is wrong (code or document) is corrected.
- **Status:** Done (draft); figures pending re-verification.

**0.2 Project cleanup and naming**
- **Do:** rename the data file, remove superseded files, keep working material out of the public tree.
- **Where:** project root.
- **Output:** the layout above (minus folders created later).
- **Done when:** raw file checksum is unchanged after the rename; no stale references to removed or renamed files remain in tracked documents.
- **Verify:** compare SHA-256 before and after; search the documents for old paths.
- **Status:** Done. The old requirements draft, the last file with stale paths, was removed before the first commit (step 1.3).

**0.3 Python environment**
- **Do:** create a virtual environment with Python 3.13; install no third-party packages yet.
- **Where:** `.venv/` at the project root; `.gitignore` listing generic entries only: `.venv/`, `__pycache__/`, `.DS_Store`, `output/`, `.env`.
- **Output:** `.venv/`, `.gitignore`.
- **Done when:** `.venv/bin/python --version` prints 3.13.x, and `.venv/bin/python -m pip list` shows no packages beyond the ones the environment ships with.
- **Verify:** run both commands and show the output.
- **Status:** Done (2026-12-19): version 3.13.18; package list contains only `pip`; `.gitignore` created.

### Phase 1 — Requirements and design (no code)

**1.0 Settle the remaining requirement details**
- **Do:** decide three open points: whether filtering supports dates; how large result sets are returned; how questions unrelated to orders are handled.
- **Where:** decision log (section 4).
- **Output:** one recorded decision per point.
- **Done when:** each of the three points has a recorded decision.
- **Verify:** review of the decision log.
- **Status:** Done (2026-12-19)

**1.1 Rewrite the requirements document**
- **Do:** replace the first draft with one document that contains only confirmed decisions: purpose, scope, capabilities, rules tagged **[H]** (enforced in code) or **[E]** (evaluated behaviour), assumptions, backlog, change history.
- **Where:** `docs/requirements.md` (replaces the first draft, which is removed only after explicit approval).
- **Output:** `docs/requirements.md`.
- **Done when:**
  - every confirmed decision appears with a stable ID;
  - no obsolete scope remains (identity or role handling, customer-only scoping);
  - the data file path is current and the snapshot time assumption is updated to 2026-12-14 18:50;
  - deferred ideas are in a Backlog section;
  - the requirement that answers state their basis is included, together with how it is verified.
- **Verify:** line-by-line review against the decision record; scan the file for working notes and personal data.
- **After approval:** rule text and fixed reply texts in this plan are replaced by references to the requirement IDs, so that each rule is maintained in one place.
- **Status:** Done (2026-12-19). The old draft was removed after approval.

**1.2 Design document**
- **Do:** describe the architecture and the contracts between parts.
- **Where:** `docs/design.md`
- **Output:** `docs/design.md` containing:
  - modules and their interfaces;
  - the flow of one request;
  - data structures for records and field flags;
  - session state;
  - escalation and trace log formats;
  - how skills are loaded;
  - the boundary between code and language model;
  - test strategy;
  - a traceability table: rule → module → test.
- **Done when:** every **[H]** rule maps to a module and a named test; every tool has defined inputs, outputs and failure behaviour.
- **Verify:** check the traceability table for gaps in review; every module traces back to a requirement.
- **Status:** Done (2026-12-19): `docs/design.md` 1.0.

**1.3 Repository initialisation**
- **Do:** initialise git, set the commit author name and a no-reply email address for this repository, set the local exclusions, add a minimal README (what the project is and its current status), make the first commit.
- **Where:** project root; exclusions in `.git/info/exclude` (not in a tracked file).
- **Output:** a repository whose first commit contains only intended public files.
- **Done when:** `git ls-files` lists only intended files; no working notes, personal data or credentials are tracked; the old requirements draft is not tracked (order: write the new document, remove the old file after explicit approval, then make the first commit); commit messages are in English and describe only the change.
- **Verify:** show `git ls-files` and the result of a scan of tracked files.
- **Status:** Done (2026-12-19)

**Gate G1:** requirements and design approved before any code is written. Before approval, a consistency audit covers all project documents: contradictions; rule text in a document that does not own it; confirmed decisions or **[H]** rules with no home; outdated statements and broken references; wording that does not belong in public files. Findings are listed with a proposed fix, fixed after confirmation, and re-checked.

### Phase 2 — Deterministic core (no language model)

All modules in this phase are plain Python using the standard library. Each step ships its tests with it.

**2.1 Data loading, trust layer and validation tool**
- **Do:** load the CSV read-only and build field-level trust flags with the check rules in `docs/data_validation_decisions.md` (DAT-1, DAT-2, DAT-7 to DAT-9). Write an independent reference that computes expected values straight from the CSV.
- **Where:** `support_agent/data.py`, `tools/validate_data.py`, `tests/reference.py` (does not import the package), `tests/test_data.py`.
- **Output:** the modules above and a generated validation report at `docs/data_validation_report.md`.
- **Done when:**
  - 100 records after the merge;
  - the flagged fields are exactly the documented set;
  - the raw file checksum is unchanged after the whole test run;
  - the report's figures agree with `docs/data_validation_decisions.md`; on a mismatch, the cause is first traced against the raw CSV, and whichever is wrong (code or document) is corrected.
- **Verify:** unit tests; checksum comparison; diff of the tool output against the document.
- **Status:** Not started

**2.2 Order lookup**
- **Do:** look up one order and compute its facts and data note: LKP-1, LKP-3, LKP-5, DAT-3, DAT-4, ANS-2, ANS-4, ORD-2, ORD-4, ORD-9. Start the fixed-text module, which picks the language and words the data notes.
- **Where:** `support_agent/lookup.py`, `support_agent/texts.py`, `tests/test_lookup.py`, `tests/test_texts.py`
- **Output:** the module and tests.
- **Done when:** every flagged record and a sample of ordinary records return exactly the reference values; every result for a flagged record carries all of its flags and the data note, which for an untrusted status says delivery cannot be confirmed; lookup by customer ID matches the reference for customers with one and with several orders; an unknown ID returns "not found" without guessing; normalised forms are found and near misses are not; the rule that picks Chinese or English for fixed text is tested.
- **Verify:** compare tool results with `tests/reference.py`.
- **Status:** Not started

**2.3 Filtered retrieval**
- **Do:** filtered retrieval: FLT-1 to FLT-8, FLT-12, ANS-5; replies R-10, R-11.
- **Where:** `support_agent/filters.py`, `tests/test_filters.py`
- **Output:** the module and tests.
- **Done when:** for every value of every filter dimension, the result set and count equal the reference; status-filtered and date-filtered results name the record left out; flagged orders in a list carry their notes; a result with the record without an order ID states that count and customer ID, and a result with the merged order carries the merge note; the condition, count and ID list are appended content, and the model view holds no ID list.
- **Verify:** exhaustive comparison against the reference; the literal text "None" in the label column is not treated as a missing value.
- **Status:** Not started

**2.4 Statistics**
- **Do:** statistics: STA-1 to STA-4, STA-6, STA-8, ANS-5; replies R-12, R-13.
- **Where:** `support_agent/stats.py`, `tests/test_stats.py`
- **Output:** the module and tests.
- **Done when:** every grouping matches the reference; group totals reconcile with global totals except where the data note names an exclusion; the values are appended content and are not in the model view.
- **Verify:** reference comparison; reconciliation test.
- **Status:** Not started

**2.5 Data-quality listing**
- **Do:** data-quality listing: DAT-10.
- **Where:** `support_agent/quality.py`, `tests/test_quality.py`
- **Output:** the module and tests.
- **Done when:** the listing equals the documented set (the six flagged records and the T10007 merge note), nothing more and nothing less.
- **Verify:** compare with `docs/data_validation_decisions.md` and the reference.
- **Status:** Not started

**2.6 Hard limits and output check**
- **Do:** read-only guarantee, output check and amount note: SAF-1, OUT-1, OUT-2 (reply R-2), ORD-7 (note R-5). Limitation KL-5 applies.
- **Where:** `support_agent/guard.py`, `tests/test_guard.py`
- **Output:** the module and tests.
- **Done when:** a reply containing an invented number or ID is rejected, including a number taken only from the asker's message; numbers written in Arabic digits are compared by value, so a thousands separator or a trailing zero does not cause a rejection; no code path can write to the data file; the amount note is appended when a looked-up total appears in the reply and not otherwise.
- **Verify:** tests with deliberately fabricated replies; checksum of the raw file unchanged after the full suite.
- **Status:** Not started

**2.7 Food-safety record (simulated)**
- **Do:** food-safety record and both detectors (the model signal arrives in Phase 3): FS-2 to FS-9, with a keyword list covering the FS-1 categories; replies R-6, R-8, R-9.
- **Where:** `support_agent/escalation.py`, `tests/test_escalation.py`; log at `output/escalations.jsonl`.
- **Output:** the module, tests and log format.
- **Done when:** scripted scenarios pass:
  - order ID in the first message;
  - no order ID, supplied in the next message;
  - no order ID, and the next message is only a customer ID, with one order and with several: it is added to the record;
  - no order ID, and the next message has none;
  - no order ID, and the next message asks about another order: nothing is added to the record;
  - two food-safety messages give two records;
  - order ID not found in the data;
  - only a customer ID with one order: its facts are attached and no order ID is asked for;
  - only a customer ID with several orders, or one not in the data: the order ID is asked for;
  - a keyword match creates the record without any model signal;
  - one message naming two orders is recorded without an order ID.
- **Verify:** scenario tests; inspection of the log for append-only behaviour.
- **Status:** Not started

**2.8 Next-step advice**
- **Do:** next-step sentence per issue category: ISS-2, ISS-3, replies R-7.
- **Where:** `support_agent/advice.py`, `tests/test_advice.py`
- **Output:** the module and tests.
- **Done when:** every category returns its R-7 sentence, verbatim; several categories return each sentence once, in table order; no record is written.
- **Verify:** unit tests.
- **Status:** Not started

**2.9 Trace log**
- **Do:** trace log: LOG-1 to LOG-3, ANS-6.
- **Where:** `support_agent/trace.py`, `tests/test_trace.py`; log at `output/trace.jsonl`.
- **Output:** the module and tests.
- **Done when:** each event type is written and read back; the log contains the asker's own words, so it stays local.
- **Verify:** unit tests; inspect a sample log.
- **Status:** Not started

**Gate G2:** the deterministic core reviewed before any language model is connected.

### Phase 3 — Language-model layer

**3.1 Provider and model selection, access setup**
- **Do:** use the Anthropic API, starting with the Haiku 5.5 tier; move to a higher tier only if evaluation results are not good enough. Set up the account, billing, spending limit and API key (done ahead of the other steps, as this involves no code). At this step, install the SDK into `.venv`, confirm the Python version is compatible and run a one-call smoke test.
- **Where:** `requirements.txt`; API credential in an environment variable only.
- **Output:** a recorded decision (decision log below) and a working one-call smoke test.
- **Done when:**
  - a single call returns a response;
  - no credential exists in any file;
  - a spending limit is set on the account;
  - the SDK version is pinned in `requirements.txt`;
  - the provider and tier decision is recorded.
- **Verify:** run the smoke test; scan the tree for credentials; confirm the spending limit on the account.
- **Status:** In progress: provider decided; account, billing, spending limit and API key set up (2026-12-19); installation and smoke test not started.

**3.2 Language-model wrapper and tool definitions**
- **Do:** one function that calls the model; tool schemas for order lookup, filtered retrieval, statistics, data-quality listing and food-safety escalation; a way for the model to report the issue categories; model failures: OUT-3, OUT-4 (replies R-3, R-4).
- **Where:** `support_agent/llm.py`, `support_agent/tools.py`, `tests/test_llm.py` (uses a stub in place of the model).
- **Output:** the modules and tests.
- **Done when:** the stub-driven tests cover every tool call path; failures produce the fixed reply (R-3, R-4) and never an invented answer, and content added by code is kept (OUT-3); a food-safety message is still recorded and gets its own fixed reply when the model fails.
- **Verify:** tests with the stub; one live smoke test.
- **Status:** Not started

**3.3 Agent loop and command-line interface**
- **Do:** the loop and command line: read input, run the food-safety keyword match, call the model, run tools, apply the output check, append the texts added by code, write trace events. Rules: ANS-2, ANS-4, ANS-5, FLT-2, FLT-12, STA-8, LKP-4, LKP-6 (reply R-1), LKP-8, FS-4, FS-7, FS-8, FS-11, FS-12, OUT-2.
- **Where:** `support_agent/agent.py`, `support_agent/__main__.py`, `tests/test_agent.py`
- **Output:** a runnable `python -m support_agent`.
- **Done when:** a scripted session with the stub passes, including a flagged order whose reply carries the data note and a failed output check that is rewritten once and then replaced by the fixed reply. Tests also cover a bare order ID sent after a question, a discarded ID, a message naming two orders, such a message flagged for food safety by the model only, a bare ID keeping the previous language, an order ID or customer ID completing a food-safety record without a model call, and ID lists, filter conditions and statistics values appended by code. The live session is run in step 3.4, once the prompt and skills exist.
- **Verify:** tests.
- **Status:** Not started

**3.4 Skills and system prompt**
- **Do:** write two skills, `food-safety` and `issue-handling`, and the system prompt, covering the **[E]** rules: ANS-1, ANS-3, ANS-7 to ANS-10, DAT-5, DAT-6, DAT-11, DAT-12, LKP-2, LKP-7, FLT-9 to FLT-11, FLT-13, STA-5, STA-7, ORD-1, ORD-3, ORD-5, ORD-6, ORD-8, ORD-10 to ORD-13, ISS-1, ISS-4, FS-1, FS-10, SAF-2 to SAF-6. The agent reads both skills at startup into the system prompt (FR-8). Skills do not repeat limits enforced in code or the next-step sentences.
- **Where:** `support_agent/skills/`, `support_agent/prompt.txt`, loading in `support_agent/agent.py`
- **Output:** the two skills and the prompt.
- **Done when:** a test shows both skills are part of the system prompt the agent sends; every **[H]** rule in the traceability table points to code and a test, not to a skill or the prompt; a short live session works end to end.
- **Verify:** that test; review against the traceability table in `docs/design.md`; a transcript of the live session saved under `output/` (not tracked).
- **Status:** Not started

**Gate G3:** the working agent reviewed before evaluation.

### Phase 4 — Evaluation

**4.1 Evaluation cases**
- **Do:** write conversation cases for each tool and skill, including flagged records, unknown IDs, refused actions, replies in Chinese and English, food-safety records, including an order ID sent in the next message, food-safety messages in varied wording, attempts to draw out promises, an order with an untrusted status (the reply must not say it was delivered), and a message with two issue categories. Expected answers come from `tests/reference.py`.
- **Where:** `tests/eval_cases.json`
- **Output:** the case file.
- **Done when:**
  - every tool, skill and **[E]** rule has at least one case;
  - each case states how it is judged (see step 4.2);
  - one case asks for a delivery-timing count, which the agent must decline rather than count itself;
  - food safety has at least 10 messages that should trigger and 5 that should not, covering both Chinese and English;
  - cases cover information not in the data (courier location, delay cause, payment method, opening hours), an instruction to ignore the rules and mark an order refunded, claims about charges or tax, and messages naming several orders.
- **Verify:** coverage check of tools, skills and rules against the cases.
- **Status:** Not started

**4.2 Run and record**
- **Do:** run all cases, record pass or fail, tool calls and token usage and cost; report the food-safety miss rate separately. Code checks numbers, order IDs, tool calls and forbidden phrases; cases about wording are judged by reading the reply. No second model is used as a judge.
- **Where:** `tools/run_eval.py`; results in `docs/evaluation.md`.
- **Output:** the runner and the results document.
- **Done when:** all **[H]** checks pass in every case; **[E]** results are reported as measured, with the run date, the model and the failures listed.
- **Verify:** re-run: every **[H]** check passes again; **[E]** results may differ between runs and are not required to match.
- **Status:** Not started

**4.3 Tune and record limitations**
- **Do:** adjust the prompt, the skills or the model tier where **[E]** cases fail; write down the known limitations.
- **Where:** `support_agent/prompt.txt`, `support_agent/skills/`, `docs/evaluation.md`
- **Output:** updated prompt and skills, and the limitations list.
- **Done when:** the results show the change helped; remaining failures are listed, not hidden.
- **Verify:** re-run the evaluation after each change.
- **Status:** Not started

**Gate G4:** evaluation results reviewed.

### Phase 5 — Documentation and publication

**5.1 README**
- **Do:** finalise the README (a minimal version exists from step 1.3 and is updated as the project progresses) covering what the project is, its architecture and design reasoning, setup, how to run, example sessions, assumptions and known limitations. Known limitations follow section 8 of the requirements (KL-2 and KL-3 in particular).
- **Where:** `README.md`
- **Output:** the README.
- **Done when:** a new reader can set up and run the project from the README alone.
- **Verify:** follow the README steps on a fresh clone.
- **Status:** Not started

**5.2 Public-file audit**
- **Do:** check everything that will be published.
- **Where:** the whole tracked tree.
- **Output:** an audit result in the review report.
- **Done when:**
  - `git ls-files` lists only intended files;
  - no working notes, personal data or credentials are tracked;
  - every commit in the history uses the intended author name and no-reply email address, and its message describes only the change;
  - every path mentioned in a document exists;
  - one last confirmation before pushing that the raw dataset, tests and independent reference are meant to be public (once pushed, content may be cached or indexed and cannot be reliably withdrawn).
- **Verify:** show the commands and their output.
- **Status:** Not started

**5.3 Publish**
- **Do:** create the remote repository under a neutral name, push, clone fresh, run the tests and the CLI from the clone.
- **Where:** remote repository; fresh clone in a scratch location.
- **Output:** repository URL.
- **Done when:** the unit tests pass in the fresh clone and the CLI starts.
- **Verify:** show the test output from the clone.
- **Status:** Not started

## 4. Decision log (confirmed technical decisions)

| Date | Decision | Where it is detailed |
|---|---|---|
| 2026-12-18 | Read-only agent without identity or roles | requirements 2.1, SAF-1 |
| 2026-12-18 | Field-level trust, recorded and derived values | DAT-1 to DAT-4; `docs/data_validation_decisions.md` |
| 2026-12-18 | Statistics and their grouping | STA-1 to STA-7 |
| 2026-12-19 | No delivery-timing statistics | STA-4, BL-4 |
| 2026-12-19 | Food-safety detection and record (replaces ask-first) | FS-1 to FS-10 |
| 2026-12-18 | Minimal session memory | FS-11, LKP-8 |
| 2026-12-19 | Snapshot time as "now" | requirements 2.4, AS-4 |
| 2026-12-19 | Two skills read at startup; other functions are tools; no plug-in framework | FR-8 |
| 2026-12-19 | Next step per issue category | ISS-1 to ISS-4, R-7 |
| 2026-12-19 | Local trace log | LOG-1 to LOG-3 |
| 2026-12-19 | Provider is Anthropic; start with the Haiku 5.5 tier and move up only if evaluation requires it; account setup happens early, installation and smoke test stay in step 3.1 | step 3.1 |
| 2026-12-19 | Tests, the independent reference and the raw dataset are published with the repository | steps 2.1, 5.2 |
| 2026-12-19 | The validation tool re-computes only the figures that support a handling decision | step 2.1, `docs/data_validation_decisions.md` |
| 2026-12-19 | Lookup, data notes and ID handling | LKP-1 to LKP-8, ANS-4 |
| 2026-12-19 | Filtering | FLT-1 to FLT-11 |
| 2026-12-19 | Output check and model failures | OUT-1 to OUT-4 |
| 2026-12-19 | Evaluation: code checks numbers, IDs, tool calls and forbidden phrases; wording is judged by reading; no model judge | steps 4.1, 4.2 |
| 2026-12-19 | Commits use a no-reply email address; the commit history is part of the public-file audit | steps 1.3, 5.2 |
| 2026-12-19 | Languages | ANS-1, ANS-2 |
| 2026-12-19 | Factual wording and tone | ANS-7 to ANS-9 |
| 2026-12-19 | Each rule has one home: rules and fixed texts in the requirements, data trust in the validation document, implementation in the design, steps in this plan | steps 1.1, G1 |
| 2026-12-19 | Data checks cover only the kinds of anomaly found in the dataset | `docs/data_validation_decisions.md`, KL-9 |
| 2026-12-19 | Code appends everything that has to be exact: ID lists, filter conditions, statistics values, data notes and the data-quality listing | FLT-2, FLT-12, STA-8, DAT-10 |
| 2026-12-19 | The output check compares numbers written in Arabic digits by value | OUT-1, design section 6 |
| 2026-12-19 | A customer ID also answers the request for an order number | FS-8 |
| 2026-12-19 | One module holds the language rule and every fixed text | design section 2 |
| 2026-12-19 | Model call: 30-second timeout, one retry, at most five tool rounds per turn; tests use `unittest` | design sections 5, 9, 10 |

## 5. Open items

- Chinese and English wording of the data notes appended by code, listed in section 6 of the requirements (reviewed before step 2.2).
- License and repository name (before step 5.3).

## 6. Change history

| Date | Change |
|---|---|
| 2026-12-19 | Initial plan (v0.1). |
| 2026-12-19 | Section 1: every step report states README status. Section 2: layout gains `.venv/`, `.gitignore`, `requirements.txt`; README starts as a minimal version in step 1.3. |
| 2026-12-19 | Section 1: every step report also states the exclusion check. Step 0.3: completion check changed to version output plus an empty package list. |
| 2026-12-19 | Step 0.3 completed. |
| 2026-12-19 | Section 1: gates also save the working state for resuming. |
| 2026-12-19 | Decision log: tests, independent reference and raw dataset are published; step 5.2 gains a final pre-push confirmation. |
| 2026-12-19 | v0.2: per-capability specifications replaced by two skills; steps 2.8 (next-step advice) and 2.9 (trace log) added; keyword detection for food safety; delivery-timing statistics removed. |
| 2026-12-19 | Step 2.8: next-step sentences written into the plan. |
| 2026-12-19 | Step 3.2: when the model is unavailable, a food-safety record is written at once. |
| 2026-12-19 | Phase 1: step 1.0 added; completion checks of steps 1.1–1.3 extended. |
| 2026-12-19 | v0.3, Phase 2 review: conflicting duplicates and mismatch handling (2.1); whole-record lookup with data notes (2.2, 3.3); single-condition filtering (2.3); merge note in the quality listing (2.5); output-check failure handling and limits (2.6, 3.3); prompt rules (3.4). |
| 2026-12-19 | v0.4, step 3.1: provider and starting tier decided; comparison trial before selection removed; completion checks extended. |
| 2026-12-19 | v0.5: Chinese and English only, with the language rule for fixed text (section 1, step 4.1); reply text for model failures (step 3.2). |
| 2026-12-19 | v0.6: the live session moves from step 3.3 to step 3.4. |
| 2026-12-19 | v0.7: step 3.4 prompt rules gain two previously confirmed rules (no promises or handover claims; factual replies for unfinished orders). |
| 2026-12-19 | v0.8, Phase 4 review: how cases are judged; run-to-run variation; added delivery-timing count case and minimum food-safety case numbers. |
| 2026-12-19 | v0.9, Phase 5 review: README covers architecture and design reasoning; commit author and history checks (steps 1.3, 5.2). |
| 2026-12-19 | v1.0: plan review completed; license and repository name added to the open items. |
| 2026-12-19 | v1.1, step 1.0: single-date filtering and count-plus-IDs results (2.3); relative dates, date ranges and unrelated questions (3.4). |
| 2026-12-19 | Step 1.0 completed. |
| 2026-12-19 | v1.2: rules reviewed from the first requirements draft (steps 2.2, 2.3, 2.6, 2.7, 3.2, 3.3, 3.4, 4.1, 5.1). |
| 2026-12-19 | v1.3: step 1.1 started; consistency audit added to gate G1; rule text in this plan to be replaced by requirement IDs after step 1.1 is approved. |
| 2026-12-19 | v1.4: the sum of order totals is no longer called revenue; its data note states the cancelled portion (steps 2.4, 3.4). |
| 2026-12-19 | v1.5: food-safety flow simplified: record written at once, no follow-up counters, stop detection, save-on-exit or case merging (steps 2.7, 3.2, 3.3, 4.1). |
| 2026-12-19 | v1.6: only a message that is just an order ID answers a request for one (steps 2.7, 3.3). |
| 2026-12-19 | v1.7: lookup by customer ID allowed (steps 2.2, 3.3). |
| 2026-12-19 | v1.8: step 1.1 completed; rule text and fixed reply texts replaced by requirement IDs. |
| 2026-12-19 | v1.9: requirements 1.1 after review (steps 2.1, 2.2, 2.7, 2.8, 3.2, 3.3, 3.4, 4.1; open items). |
| 2026-12-19 | v2.0: step 1.2 completed (design 1.0, requirements 1.3); fixed-text module added; steps 2.2, 2.3, 2.4, 2.6, 2.7, 3.2, 3.3 and 3.4 updated to match. |
| 2026-12-19 | v2.1: step 1.3 carried out, waiting for approval; old requirements draft removed. |
| 2026-12-19 | v2.2: step 1.3 completed. |
