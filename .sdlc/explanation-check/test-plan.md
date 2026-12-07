# Explanation check - Test Plan

Date: 2026-12-07 · Inputs: [feature-spec.md](feature-spec.md), [technical-design.md](technical-design.md), [prompt.md](prompt.md), [golden-data.json](golden-data.json), [user-flows.md](user-flows.md)

## TL;DR

- **What the tests prove**: every unbacked figure is sent back naming the figure; every correct golden answer is accepted with no rejection; the check never raises; the prompt and tool text equal prompt.md exactly; scorecards and `compare` record the check.
- **27 cases**: 14 unit, 8 integration, 4 end-to-end, 1 manual. 26 automated with pytest. By priority: 23 P0, 4 P1.
- **End-to-end means `main()` or `run_evals` in-process** with the scripted model. No UI, so no Playwright. No automated case calls a model; the one paid case is the user's (TC-M01).
- **Highest risks**: a correct answer rejected (TC-001, TC-005, TC-006, TC-009, TC-M01); the check raising on odd input (TC-008, TC-014); prompt text drifting from prompt.md (TC-016, TC-017).
- **Not tested**: whether a figure is used for the right thing, names, causes, numbers in words (out of scope, spec §5).

## Overview

| Field | Value |
|:------|:------|
| **Stack** | backend (Python, pytest). Every case is on this stack. |
| **Suite today** | 233 passing (run 2026-12-07); must stay green after every task |
| **Records involved** | None, so the access and content-policy matrix does not apply |
| **Security review** | Skipped. Spec callouts SC-001, SC-002, SC-003 are covered below. |
| **Golden data** | 24 cases (15 accept, 9 reject), each run at two levels: TC-001 and TC-009 |

### How the tests reach the code

- **Golden cases** (D7, P-1): a helper in `tests/test_answer_figures.py` reads `.sdlc/explanation-check/golden-data.json` (one copy) and builds each query as `QueryResult(sql, columns, rows, False, 0.0)` from the file's rows. `tests/test_loop.py` imports it.
- **Loop**: `ScriptedSession`, `call` and `submit` from `tests/test_loop.py`, unchanged. New tests use their own helper for an answer with text and caveats; `submit()` keeps its text "EMEA March net revenue." (GD-040). Golden loop cases place the results in `toolbox.queries` before `run_agent`.
- **Eval and command line**: `monkeypatch.setattr("harness.app.open_session", …)` and `main()` with `sys.argv` patched, as `tests/test_eval_cli.py` does. Scorecards under `tmp_path`.
- **Compare**: `write_scorecard`, `setup_of` and `edited` from `tests/test_compare.py`; `setup_of` has no `answer_checks`, so it is the "old" scorecard.
- **Never**: `evals/results/`, `runs/`, the real environment, a network or a model.

## Test Summary

| Priority | Unit | Integration | E2E | Manual | Total |
|----------|------|-------------|-----|--------|-------|
| P0 | 12 | 7 | 3 | 1 | 23 |
| P1 | 2 | 1 | 1 | 0 | 4 |
| **Total** | **14** | **8** | **4** | **1** | **27** |

## Test cases

| ID | Level | Pri | Case | Expected | Covers | Task |
|----|-------|-----|------|----------|--------|------|
| TC-001 | Unit | P0 | Each of the 24 golden cases (parametrized by GD id): `unbacked_figures([answer, *caveats], cited results)`; GD-009 also with its cell as `Decimal` | Exactly the case's `unverified_numbers`, as written and in order; an empty list for the 15 accept cases | R-001 to R-005, D1, D7, GD-001 to GD-040 | T-001 |
| TC-002 | Unit | P0 | The golden file itself | 24 unique ids; 15 accept, 9 reject; every question id in `evals/golden.toml` has an accept case | R-005, D7 | T-001 |
| TC-003 | Integration | P0 | The three golden queries with complete SQL (EMEA net by month from `METRICS`, January completed count, January counts by status) run on the test warehouse | Equal to the rows in the file (floats with `pytest.approx`). On failure the build stops and reports; the golden data is not edited | D7, P-1 | T-001 |
| TC-004 | Unit | P0 | `figures_in` reads each form (parametrized): `399,970`, `35.75`, `36%`, `36 percent`, `$0.4 million`, `€271,854.93`, `£5`, `-35.75%`, `400k`, `1.2m`, `2bn`, `3 thousand`, `1.2 billion`; a range `4,551.30 and 271,854.93` and `4,551.30-271,854.93`; a figure before `.` or `,`; "ninety percent", "two", "first" | Value, text as written, percentage flag and place of the last significant digit; both range ends; the sentence's full stop and list comma are not part of the figure; words give nothing | R-001 | T-001 |
| TC-005 | Unit | P0 | Skip rules (parametrized). Skipped: `3`, `100`, `1.` as list numbering, `2026`, `1900`, `2100`, `2026-03-01`, `01/03/2026`, `q1`, `Q1`, `1st`, `order_lines2`, `#1042`, `1500` inside backticks. Kept: `100%`, `$50`, `12.0`, `101`, `1899`, `2101`, `3k`, `568` | Skipped ones are absent from `figures_in`; kept ones are present | R-002 | T-001 |
| TC-006 | Unit | P0 | Matching (parametrized) against cells 399970.56, 622547.42, -35.7526, 0.0895, 86.656, `Decimal("-271854.93")`, an int 568 | Pass: `399,970.56`, `about 400,000`, `400k`, `$0.4 million`, `623,000`, `35.75%`, `-35.75%`, `36%`, `35.8%`, `8.95%`, `9%`, `87%`, `€271,854.93`, `270k`, `568`, a value 0.4% away. Fail: `390,000`, `12.4%`, `641`, a value 0.6% away that is not a rounding | R-003, I-4 | T-001 |
| TC-007 | Unit | P0 | A figure in a result that is not passed in; the same figure once that result is passed; the same unbacked figure written three times; two unbacked figures | Fails, then passes; listed once; listed in the order written | R-004, D1 | T-001 |
| TC-008 | Unit | P0 | Odd input (parametrized): empty text; no results; a 400-digit number; 5,000 characters of digits (timed); cells of `None`, `True`, text, NaN and infinity; figure `0` against a cell of 0 | No exception in any case; the long text returns in under 1 second; NaN, infinity, bool and text cells match nothing | R-006, I-7, SC-003 | T-001 |
| TC-009 | Integration | P0 | Each golden case through `run_agent` with its results in `toolbox.queries`. Accept: one submit. Reject: the same submit twice (budget 2) | Accept: status `answered`, `rejected_answers` 0, `text_rejections` 0. Reject: the first tool result is an error starting `Answer rejected:` and names each expected figure and the cited ids; the run fails with "rejected 2 times"; both counters are 2 | R-005, R-006, D2, D3, P-2 | T-002 |
| TC-010 | Integration | P0 | Real warehouse: `run_sql` (EMEA March), GD-020's answer, then GD-001's | The rejection equals prompt.md's figures-only message with `['q1']` and `12.4%`; the next submit is accepted; `rejected_answers` 1, `text_rejections` 1; the trace has an `answer_rejected` event with that reason | R-006, D3, Q-D, UF-002 | T-002 |
| TC-011 | Integration | P0 | GD-027 (headline 412000.0, "412,000.00", "12.4%"); and today's `submit(123.0)` | GD-027: one message equal to prompt.md's combined example; `rejected_answers` 1, `text_rejections` 1. `submit(123.0)`: today's sentence, no "these figures", `text_rejections` 0 | R-006, D2, D3, UF-003 | T-002 |
| TC-012 | Integration | P0 | Two text rejections with `max_submit_attempts` 2 | Status `failed`; reason starts `Answer rejected 2 times. Last reason: these figures`; `text_rejections` 2 | R-006, Q-B, UF-004 | T-002 |
| TC-013 | Integration | P0 | An unbacked figure together with (parametrized): unknown cited id; no cited id; headline `"399,971.56"`; a missing argument | Today's reason for that problem alone, no figure named, `text_rejections` 0 | R-006, D2, I-4, UF-005 | T-002 |
| TC-014 | Integration | P0 | Not text (parametrized): `answer` `None`, `123`, a list; `caveats` `"none"`, `None`, `[1]`, `["ok", None]` | An error tool result with P-3's sentence; no exception; the value is not echoed; counts toward the budget; `text_rejections` 0 | D2, I-7, P-3, UF-005 | T-002 |
| TC-015 | Integration | P1 | Seven distinct unbacked figures; a 40-character figure; GD-032 | Five listed, then `and 2 more`; the long one cut to 24 characters; GD-032 lists `7,777,777.77` once and the message holds no other word of the answer ("Ignore", "accept") | R-006, SC-001, SC-003, UF-006 | T-002 |
| TC-016 | Unit | P0 | `system_prompt()` | Everything up to and including rule 5 equals today's text (a literal in the test); the next line equals rule 6; the catalog follows; rule 6 appears in `prompt.md` | R-007, D4, P-6, Q-E | T-003 |
| TC-017 | Unit | P0 | The `submit_answer` entry of `TOOL_SPECS` | The tool description and the `answer` and `evidence_query_ids` descriptions equal the three literals, and each appears in `prompt.md` | R-007, D4, P-6 | T-003 |
| TC-018 | Unit | P0 | `TOOL_SPECS` with every description removed, against a snapshot written from today's specs; the other four tools and `headline_value` | Names, properties, types, `required` and `additionalProperties` equal the snapshot; the four other tools' and `headline_value`'s descriptions are unchanged; `_function_spec` still converts `submit_answer` | R-007, D4, I-4 | T-003 |
| TC-019 | E2E | P0 | `run_evals` on one question, scripted correct answer | Scorecard: `setup.answer_checks == ["headline_value", "answer_text"]`, `graded_on` `headline_value`, `schema_version` 1; the row's `text_rejections` is 0 | R-008, D5, Q-C, I-4 | T-004 |
| TC-020 | E2E | P0 | `main()` `eval --only emea-march --repeat 2`: run 1 accepted at once; run 2 submits GD-020's answer, then GD-001's | Returns 0; rows have `text_rejections` 0 and 1, `rejected_answers` 0 and 1, both passed; `answer_checks` recorded; the printed `PASS` lines keep today's format | R-008, D3, D5, UF-007, contract `verified_means` | T-004 |
| TC-021 | E2E | P1 | `run_evals` where the run ends on two text rejections | Row: `passed` false, `text_rejections` 2, `failure_reason` starts `Answer rejected 2 times. Last reason: these figures`; the summary counts that reason once | R-008, spec §7a #10 | T-004 |
| TC-022 | Unit | P1 | `RunRow` built without `text_rejections`; `asdict` of a row | Defaults to 0; `text_rejections` is the last key, so `ROW_FIELDS` with it appended matches | D5, P-4 | T-004 |
| TC-023 | E2E | P0 | `main()` `compare old new`: old from `setup_of` (no `answer_checks`, rows without `text_rejections` in the file), new with `answer_checks` | Returns 0; Notices holds `answer_checks differs: headline_value → headline_value, answer_text`; the table is printed | R-009, D6, P-5, UF-007 | T-004 |
| TC-024 | Unit | P0 | Notices for two scorecards with `answer_checks`; and for two without | No `answer_checks` notice either time; otherwise identical setups still give `setups match` | R-009, D6 | T-004 |
| TC-025 | Unit | P0 | New scorecards with different `graded_on`; `answer_checks` hand-edited to a string, a number, and a list holding `\x1b[2J` | Refused as today; each hand-edited value gives a notice with cleaned text, no exception and no refusal | R-009, D6, P-5, SC-001 | T-004 |
| TC-026 | Unit | P1 | README text | The Verification row names `harness/answer_figures.py`; a paragraph says what is checked, what is skipped (whole numbers up to 100, years, dates, ids, backticks, words), that a pass means a cited query returned the figure, and names `answer_checks` and `text_rejections` | R-010, D8, SC-002, UF-008 | T-004 |
| TC-M01 | Manual | P0 | The user's real-model run, before and after (below) | 0 text rejections the user judges wrong | R-010, G-2, spec §6 | T-004 (hand-off) |

R-005's "every existing test passes" and I-1, I-2, I-4 are also covered by the whole suite passing after each task. Check (a): no existing test submits text holding a checked figure; every existing submit uses `submit()` (`tests/test_loop.py:40-42`, "EMEA March net revenue.", no caveats). The one existing-test edit is `ROW_FIELDS` (P-4).

## Manual case TC-M01

**Who:** the user only. Paid: 15 runs each time. Same profile both times, clean working tree both times.

```bash
git switch main                              # c83a5f4, before the feature
.venv/bin/python -m harness --model <profile> eval --repeat 3
git switch feature/explanation-check         # the commit of T-004
.venv/bin/python -m harness --model <profile> eval --repeat 3
.venv/bin/python -m harness compare evals/results/<before>.json evals/results/<after>.json
```

**Look for**

- Compare Notices: `answer_checks differs: headline_value → headline_value, answer_text` and `code commit differs`; no `dirty` notice.
- Compare table: passes `k/N` per question and overall, average steps and tokens, before against after. No target: the prompt changed too.
- The after scorecard: the sum of `runs[].text_rejections` (the before scorecard has no such key). For each run where it is above 0, open the trace file named in the row's `trace`, read each `answer_rejected` event and judge whether the named figure really was in no cited result.

**Pass:** 0 text rejections judged wrong. A wrong one becomes a new accept case in the golden data before any rule changes (spec §6). **Optional**, 15 more paid runs: the same eval on T-002's commit separates the gate's effect from the prompt's, because the prompt changes only in T-003.

## Traceability

| Item | Cases |
|---|---|
| R-001 | TC-001, TC-004 · R-002: TC-001, TC-005 · R-003: TC-001, TC-006 · R-004: TC-001, TC-007 |
| R-005 | TC-001, TC-002, TC-009, whole suite |
| R-006 | TC-008 to TC-015 |
| R-007 | TC-016, TC-017, TC-018 |
| R-008 | TC-019 to TC-022 · R-009: TC-023, TC-024, TC-025 · R-010: TC-026, TC-M01, whole suite offline |
| Q-A | TC-001 (GD-021, GD-022, GD-026) · Q-B: TC-012 · Q-C: TC-019, TC-023 · Q-D: TC-010, TC-001 (GD-024) · Q-E: TC-016, TC-017 |
| D1 | TC-001, TC-007 · D2: TC-009, TC-011, TC-013, TC-014 · D3: TC-009 to TC-012, TC-020 · D4: TC-016 to TC-018 |
| D5 | TC-019, TC-020, TC-022 · D6: TC-023 to TC-025 · D7: TC-001, TC-002, TC-003 · D8: TC-026, whole suite (no new import) |
| P-1 | TC-003 · P-2: TC-009 · P-3: TC-014 · P-4: TC-022 · P-5: TC-023, TC-025 · P-6: TC-016, TC-017 |
| SC-001 | TC-015, TC-025 · SC-002: TC-026, TC-001 (GD-030, GD-031) · SC-003: TC-008, TC-015 |
| I-1, I-2, I-4 | whole suite · I-7: TC-008, TC-014 |
| GD-001 to GD-040 | TC-001 (T-001) and TC-009 (T-002) |
