# Explanation check - Task Breakdown

Date: 2026-12-07 · Inputs: [technical-design.md](technical-design.md), [prompt.md](prompt.md), [user-flows.md](user-flows.md), [test-plan.md](test-plan.md)

## TL;DR

- **4 tasks.** T-001 proves the figure rules on the 24 golden cases before the loop is touched; T-002 is the first one a user can see (`ask` sends an unbacked figure back).
- **Critical path**: T-001 → T-002 → T-003 → T-004 → the user's real-model run (TC-M01).
- **Most risk**: T-001 (a rule that rejects a correct answer) and T-002 (`_submit` order, and the size of `harness/loop.py`: 172 lines now, about 200 planned, stop at about 280).
- **The prompt changes in T-003 only**, so its commit isolates the effect of telling the model the rule.
- Each task is test-first and leaves the suite green (233 today). All tests offline; no model is ever called.

## Dependency Graph

```mermaid
graph LR
    T001[T-001 figure rules on the golden cases] --> T002[T-002 the gate in the loop]
    T002 --> T003[T-003 prompt and tool text]
    T002 --> T004[T-004 scorecard, eval, compare, README]
    T003 --> T004
    T004 --> M[TC-M01 user's real-model run]
```

## Task List

| ID | Title | Blocked by | Complexity | Status |
|----|-------|-----------|-----------|--------|
| T-001 | `harness/answer_figures.py` reads figures and names the unbacked ones; proven on the 24 golden cases | None | M | done |
| T-002 | The loop rejects unbacked figures: one combined rejection, non-text rejected, counters, budget | T-001 | M | done |
| T-003 | The system prompt and `submit_answer` text state the rule, exactly as prompt.md | T-002 | S | done |
| T-004 | Scorecards record the check, `compare` notices it, README | T-002, T-003 | M | done |

T-002 needs T-001's functions. T-003 follows T-002 so the model is never told a rule the harness does not yet enforce. T-004 needs `RunResult.text_rejections` from T-002 and comes last because the README describes the finished gate and prompt.

## Rules for every task

- Write the listed tests first, see them fail, then make them pass. The whole suite stays green. No existing test is deleted and no assertion weakened (I-1); the one planned edit to an existing test is `ROW_FIELDS` in T-004 (P-4).
- Code limits: functions ≤ 40 lines, files ≤ 300, nesting ≤ 3, complexity ≤ 10, ≤ 4 parameters.
- **Stop and report, do not move code or create a module**, if `harness/loop.py` would pass about 280 lines, if a file outside the task's list would have to change, or if any decision D1 to D8 or P-1 to P-6 would have to change. A golden case that cannot pass without changing a rule in R-001 to R-004 is also a stop.
- Hard stops (goal contract): no paid call, no key read, no prompt or tool-description text beyond prompt.md, no git beyond SA-1, checkpoint after each task.
- No new dependency: `re` and `decimal` only. Tests never touch `evals/results/`, `runs/`, the real environment or a network.
- Errors stay visible: nothing in the check catches a broad exception to stay quiet; it is written so the odd inputs in TC-008 do not raise.

---

## T-001: Figure rules, proven on the golden cases

**Covers:** R-001, R-002, R-003, R-004, R-005 (rule level), D1, D7, D8, Q-A, P-1, I-7, SC-003 · **Flows:** UF-001, UF-006, UF-008 · **Tests:** TC-001 to TC-008

**Files it may touch**

| File | Change |
|---|---|
| `tests/test_answer_figures.py` (new) | The golden loader (reads `.sdlc/explanation-check/golden-data.json`, builds `QueryResult`s from its rows); TC-001 to TC-008 |
| `harness/answer_figures.py` (new, about 120 lines) | `figures_in(text)` and `unbacked_figures(texts, results)` with small helpers: one pattern with no nested repetition, the skip rules, the rounding match. Imports `numbers_in` and `EVIDENCE_TOLERANCE` from `harness.checks` |

**Acceptance criteria**

- [ ] All 24 golden cases return exactly their `unverified_numbers` (empty for the 15 accept cases), GD-009 also with a `Decimal` cell.
- [ ] Each written form in R-001 is read and each skip in R-002 holds, including a figure followed by a full stop or comma.
- [ ] Matching: 0.5% or equal after rounding to the written digit; sign ignored; a percentage tried as written and divided by 100.
- [ ] No input in TC-008 raises; 5,000 characters of digits return in under 1 second.
- [ ] `harness/checks.py` and `harness/loop.py` are unchanged; the 233 existing tests pass unchanged.

**Notes:** if TC-003 (golden rows against the test warehouse) fails, stop and report; do not edit the golden data.

## T-002: The gate in the loop

**Covers:** R-005 (loop level), R-006, D2, D3, Q-B, Q-D, P-2, P-3, I-4, I-7, SC-001 · **Flows:** UF-001 to UF-006 · **Tests:** TC-009 to TC-015

**Files it may touch**

| File | Change |
|---|---|
| `tests/test_loop.py` | A helper for an answer with text and caveats; TC-009 to TC-015. `submit()` and every existing test stay as they are |
| `harness/loop.py` (172 → about 200 lines) | `_submit` in D2's order: argument names, headline is a number, `answer` and `caveats` are text (P-3's sentence), cited ids valid; then the headline check and `unbacked_figures` together; a helper that builds the one reason (headline sentence unchanged, then prompt.md's figure sentence: up to 5 figures cut to 24 characters, `and N more`, cited ids, how to fix); `RunResult.text_rejections` |

**Acceptance criteria**

- [ ] The 15 accept cases end `answered` with no rejection; the 9 reject cases are rejected naming each expected figure.
- [ ] A text-only rejection equals prompt.md's first message; a wrong headline with unbacked figures gives one rejection equal to its second.
- [ ] An earlier failure (arguments, headline type, non-text, ids) is reported alone, with today's wording where it exists.
- [ ] `text_rejections` counts only rejections that named a figure; every rejection still counts in `rejected_answers` and toward `max_submit_attempts`.
- [ ] Nothing but figure text from the answer is echoed. `SYSTEM_PROMPT` and `harness/tools.py` are unchanged in this task.
- [ ] `harness/loop.py` is under about 280 lines; the 233 existing tests pass unchanged.

## T-003: The prompt and tool text

**Covers:** R-007, D4, Q-E, P-6 · **Flows:** UF-002 (precondition) · **Tests:** TC-016 to TC-018

**Files it may touch**

| File | Change |
|---|---|
| `tests/test_loop.py` | TC-016 to TC-018, with rule 6 and the three descriptions as literals copied from prompt.md |
| `harness/loop.py` | `SYSTEM_PROMPT` gains rule 6 as one line. Nothing else |
| `harness/tools.py` | `submit_answer`: the tool description, the `answer` description and a new `evidence_query_ids` description. Nothing else |

**Acceptance criteria**

- [ ] `system_prompt()` holds rules 1 to 5 byte for byte as today, then rule 6 exactly as prompt.md.
- [ ] The three descriptions equal prompt.md exactly; every tool's schema with descriptions removed equals today's; no other description changes.
- [ ] The commit holds only this change, so the prompt's effect can be measured on its own.

**Notes:** check (c): no existing test asserts prompt or description text (`tests/test_config_and_evals.py:40` checks only a tool name), so none breaks. Rule 6 is 379 characters on one line, against 119 for the longest line in `loop.py` today; no line-length rule is configured, and breaking the line would risk the exact text. Any wording change is a hard stop.

## T-004: Scorecards, eval, compare and the README

**Covers:** R-008, R-009, R-010, D5, D6, D8, Q-C, P-4, P-5, SC-002 · **Flows:** UF-007, UF-008 · **Tests:** TC-019 to TC-026; hands over TC-M01

**Files it may touch**

| File | Change |
|---|---|
| `tests/test_eval_scorecard.py` | TC-019 to TC-022; `ROW_FIELDS` gains `"text_rejections"` at the end (P-4) |
| `tests/test_compare.py` | TC-023 to TC-025 |
| `harness/scorecard.py` | `answer_checks` in `setup_record`; `RunRow.text_rejections: int = 0` as the last field |
| `harness/evals.py` | `grade_one` copies `text_rejections`; printed lines unchanged |
| `harness/compare.py` | `_notices` compares `answer_checks`, a missing one read as headline only, shown as comma-joined text (P-5) |
| `README.md` | The rule in one paragraph with its limits; `answer_checks` and `text_rejections` under scorecards; the Verification row names `harness/answer_figures.py` |

**Acceptance criteria**

- [ ] A new scorecard has `setup.answer_checks`, `graded_on` `headline_value`, `schema_version` 1 and `text_rejections` on every row.
- [ ] A scripted `main()` eval shows one answer accepted and one sent back for an unbacked figure, then accepted, with `text_rejections` 0 and 1.
- [ ] An old scorecard compares with a new one: exit 0, the `answer_checks` notice, the table. Two alike give no such notice. A different `graded_on` is still refused.
- [ ] `harness/compare_read.py` and `harness/compare_text.py` are unchanged.
- [ ] The checkpoint message gives the user TC-M01's commands and what to look for.

---

## Coverage check

Every automated case belongs to exactly one task: T-001 has TC-001 to TC-008; T-002 has TC-009 to TC-015; T-003 has TC-016 to TC-018; T-004 has TC-019 to TC-026 and hands over TC-M01. The 24 `GD-` cases are proven in T-001 (rules) and again in T-002 (loop). R-001 to R-010, Q-A to Q-E, D1 to D8, P-1 to P-6 and SC-001 to SC-003 each map to a task and at least one case (test-plan.md, Traceability).
