# Eval baseline - Test Plan

Date: 2026-12-06 · Inputs: [feature-spec.md](feature-spec.md), [technical-design.md](technical-design.md), [user-flows.md](user-flows.md), [golden-data.md](golden-data.md)

## TL;DR

- **What the tests prove**: an eval run with repeats writes a correct, complete, secret-free scorecard, never overwrites one, and survives failing runs, all without a model.
- **23 cases**: 4 end-to-end, 10 integration, 8 unit, 1 manual. By priority: 13 P0, 10 P1. 22 are automated with pytest.
- **End-to-end here means the command line**, not a browser: tests call `harness.__main__.main()` with real arguments and a scripted model. There is no UI, so there are no Playwright cases.
- **Highest risks and their cover**: a secret in a committed file (TC-SEC-001, TC-SEC-002, TC-017); a write outside `evals/results/` or an overwrite (TC-SEC-003, TC-004, TC-015); a summary that disagrees with its rows (TC-005, TC-006, TC-016).
- **Not tested**: real model behaviour (the baseline itself is the one manual case, after merge) and everything Deferred in the spec.

## Overview

| Field | Value |
|:------|:------|
| **Feature** | Eval baseline |
| **Stack** | backend (Python). Every case below is on this stack. |
| **Test framework** | pytest, offline: no model, server or network |
| **Total test cases** | 23 |
| **Records involved** | None. Local files only, so the access and content-policy matrix does not apply. |
| **Security review** | Skipped (exposure `personal`). The spec's callouts SC-001 to SC-004 are covered instead. |

### How the tests reach the code

- **Scripted model (D7)**: tests replace `harness.app.open_session` with a function that returns a `ScriptedSession` (from `tests/test_loop.py`) per run. The real `ask`, trace, toolbox and eval loop all run.
- **Temporary project root**: tests build a `Config` (or a small `harness.toml`) whose root is `tmp_path` and whose warehouse is the `warehouse_path` fixture. Scorecards land in `tmp_path/evals/results/` and traces in `tmp_path/runs/`, never in the repo.
- **Pinned scorecard name**: `scorecard_path` takes the start time as an argument, so name tests pass a fixed time. Clash tests pin the name with `monkeypatch`.
- **Scripted "right answer"**: a run that should pass calls `run_sql` with the question's own expected SQL, then `submit_answer` with that value and query id `q1`. A "wrong number" run does the same with `SELECT 123.0 AS n`.

## Test Summary

| Priority | Unit | Integration | E2E (CLI) | Manual | Total |
|----------|------|-------------|-----------|--------|-------|
| P0 | 5 | 4 | 4 | 0 | 13 |
| P1 | 3 | 6 | 0 | 1 | 10 |
| P2 | 0 | 0 | 0 | 0 | 0 |
| **Total** | **8** | **10** | **4** | **1** | **23** |

Automation: 22 automated with pytest (96%), 1 manual (needs a real model and credentials). No Playwright, performance or accessibility cases: there is no UI and no service.

---

## E2E cases (command line)

Each case calls `main()` in-process with `sys.argv` patched, a temporary `harness.toml`, and a scripted model. A subprocess cannot take a scripted model, so in-process is the outermost seam.

Shared preconditions: `tmp_path/harness.toml` with profile `local` (`provider = "openai_compatible"`, `model = "qwen2.5:14b"`, `api_key = "ollama"`), `max_steps = 8`, warehouse path = the fixture warehouse; `open_session` patched.

### E2E-001: Eval with repeats writes a complete scorecard

| Field | Value |
|:------|:------|
| **Priority** | P0 |
| **Requirement** | R-002, R-003, R-004, R-010 |
| **User flow** | UF-001 |
| **Test case** | TC-001 · Golden: GD-001 to GD-005 |
| **Test file** | filled in by build |

**Objective:** the full happy path over the five real golden questions works from the command line.

| # | Action | Test data | Expected result |
|---|--------|-----------|-----------------|
| 1 | Script every run to answer correctly | For each question in `evals/golden.toml`: its expected SQL, then submit | — |
| 2 | Run the command | `--config <tmp>/harness.toml eval --repeat 2 --questions evals/golden.toml` | Returns 0 |
| 3 | Read stdout | — | A first line with `10` runs, the profile and model (P-3); 10 lines with `PASS`, a question id and a repeat number; the scorecard path; an overall `10/10` |
| 4 | Read the one file in `<tmp>/evals/results/` | — | Name matches `\d{8}-\d{4}-local-qwen2.5-14b.json`; `status == "complete"`; 10 rows; each question id has repeats 1 and 2 |
| 5 | Check each row against the golden assertions | — | `expected == expected_value(config, question)`; `passed` is true; `failure_reason == ""` |

**Postconditions:** 10 trace files in `<tmp>/runs/`, each name ending `-r1.jsonl` or `-r2.jsonl`.

### E2E-002: A repeat below 1 is refused before anything runs

| Field | Value |
|:------|:------|
| **Priority** | P0 |
| **Requirement** | R-002 (D4) |
| **User flow** | UF-003 |
| **Test case** | TC-002 |

**Objective:** a bad `--repeat` costs nothing.

| # | Action | Test data | Expected result |
|---|--------|-----------|-----------------|
| 1 | Run the command, once per value | `eval --repeat 0`, `--repeat -1`, `--repeat abc` | `SystemExit` with code 2; stderr contains `--repeat` |
| 2 | Check side effects | — | `open_session` was never called; `<tmp>/evals/results/` does not exist or is empty |
| 3 | Parse without the flag | `eval` | `args.repeat == 1` |

**Postconditions:** no files written.

### E2E-003: Failing runs become failed rows and the eval finishes

| Field | Value |
|:------|:------|
| **Priority** | P0 |
| **Requirement** | R-006, R-010, R-012 |
| **User flow** | UF-005 |
| **Test case** | TC-003 |

**Objective:** an unavailable model never stops the eval, and fast repeats keep separate traces.

| # | Action | Test data | Expected result |
|---|--------|-----------|-----------------|
| 1 | Script every run to raise | `ModelUnavailable("server down")` | — |
| 2 | Run the command | `eval --only emea-march --repeat 2` | Returns 1; two `FAIL` lines |
| 3 | Read the scorecard | — | 2 rows, both `passed == false`, `failure_reason == "server down"`, `headline_value` null; overall `passed 0, total 2` |
| 4 | Compare the rows' `trace` values with `<tmp>/runs/` | — | Two different names; both files exist |

**Postconditions:** scorecard `status == "complete"`.

### E2E-004: An existing scorecard is never overwritten

| Field | Value |
|:------|:------|
| **Priority** | P0 |
| **Requirement** | R-003 (D9) |
| **User flow** | UF-004 |
| **Test case** | TC-004 |

**Objective:** a name clash stops the eval before any model call.

| # | Action | Test data | Expected result |
|---|--------|-----------|-----------------|
| 1 | Pin the scorecard name and create that file | Content `{"keep": "me"}` | — |
| 2 | Run the command | `eval --only emea-march` | Raises an error whose message names the file (non-zero exit) |
| 3 | Check side effects | — | File content unchanged; `open_session` never called |

**Postconditions:** exactly one file in the results folder.

---

## Integration cases

`run_evals` or `ask` called directly, with `open_session` patched. Stack: backend.

| TC | Pri | Given | When | Then | Req / Decision | Flow | Golden |
|----|-----|-------|------|------|----------------|------|--------|
| TC-005 | P0 | Two questions (`emea-march` = A, `completed-orders-jan` = B) in a temporary questions file. Scripts: A right, right, `ModelUnavailable("server down")`; B wrong number, wrong number, `list_tables` until the step budget ends. Turns carry usage. | `run_evals(config, path, "", 3)` | 6 rows, each with all 16 fields of R-004 and the values of its run. Summary: A 2/3, B 0/3, overall 2/6, each with `pass_rate`. `failure_reasons == {"wrong number": 2, "server down": 1, "Step budget of 8 used up without an accepted answer.": 1}`. Every average equals the mean of its rows. `setup.question_ids` lists A and B. | R-004, R-005, R-009, D6, D7 | UF-001, UF-005 | GD-001, GD-002 |
| TC-006 | P0 | One question × 3, all answered right; the turns of one run carry no usage | The eval runs | That row has `input_tokens` and `output_tokens` null, not 0. Token averages are the mean of the other two rows. | R-007 | UF-005 | GD-001 |
| TC-007 | P1 | The real `evals/golden.toml` | `run_evals(config, path, "emea-change")` with no repeat given | 1 row with `repeat == 1`; `setup.repeat == 1`; `setup.question_ids == ["emea-change"]` | R-002, R-004 (Q6) | UF-002 | GD-004 |
| TC-008 | P1 | The real golden file | `run_evals` with `only="no-such-id"` | An error naming the id; no file in the results folder; `open_session` never called (P-1) | R-002 | UF-002 | — |
| TC-009 | P0 | Two configs that differ only in `effort` (`low`, `high`) | One eval each | Each scorecard has `schema_version == 1`, `status == "complete"`, a `started_at`, `setup.profile` with exactly name, provider, model, effort, max_tokens, fallbacks, recover_text_tool_calls, base_url; `setup.limits` equal to the config's limits; `setup.repeat`. The two files differ in `setup.profile.effort`. | R-011, D5 | UF-001 | — |
| TC-010 | P1 | A session whose `step()` raises `RuntimeError("bug")` | The eval runs | `RuntimeError` propagates. The claimed file still exists with `status == "incomplete"`, the setup and no rows. No temporary file is left in the folder. | D9 (nothing swallowed) | UF-007 | — |
| TC-011 | P1 | A config whose warehouse path does not exist | The eval runs | The existing DuckDB error is raised; the results folder holds no file; `open_session` never called (P-2) | R-003, spec §9 reliability | UF-007 | — |
| TC-018 | P1 | The project root is `tmp_path`, which is not a git repository | The eval runs | It completes; `setup.code == {"commit": null, "dirty": null}` | R-011, D8 | UF-007 | — |
| TC-SEC-001 | P0 | Profile with `api_key = "sk-test-SECRET"` and `base_url = "http://user:pw@host:1/v1?token=abc"` | An eval writes its scorecard | The file's text contains none of `api_key`, `sk-test-SECRET`, `pw@`, `token=abc`. `setup.profile.base_url == "http://host:1/v1"`. | R-008, D3 (SC-001) | UF-006 | — |
| TC-SEC-002 | P1 | The same profile | `ask(config, question, echo=False)` with a scripted session | The trace's `run_start` line contains neither `api_key` nor `sk-test-SECRET` | D10 (SC-001) | UF-006 | — |

## Unit cases

Stack: backend.

| TC | Pri | Given | When | Then | Req / Decision | Flow |
|----|-----|-------|------|------|----------------|------|
| TC-012 | P0 | Scripted turns: a `run_sql` that errors (`DELETE FROM orders`), the right query, a made-up answer (`123.0`), then the right answer | `run_agent` | `status == "answered"`, `tool_errors == 1`, `rejected_answers == 1`, `recovered_tool_calls == 0`, `seconds >= 0`. The rejected answer did not count as a tool error. | R-001, D1 | UF-001 |
| TC-013 | P0 | A turn with 2 tool calls and `recovered_from_text=True`, then an ordinary turn | `run_agent` | `recovered_tool_calls == 2` | R-001, D1 | UF-001 |
| TC-014 | P0 | The same question and the same second | `Trace(folder, q, False, "r1")` and `Trace(folder, q, False, "r2")`; also `Trace(folder, q, False)` | The two labelled paths differ and end `-r1.jsonl` and `-r2.jsonl`. The unlabelled name keeps today's form `YYYYmmdd-HHMMSS-<slug>.jsonl`. | R-012, D2 | UF-001, UF-005 |
| TC-015 | P0 | An empty results folder that does not exist yet | `claim(path, setup)`, then `claim` again, then `finish(path, setup, rows)` | First claim creates the folder and a file with `schema_version`, `status == "incomplete"`, `started_at`, `setup`. Second claim raises and leaves the bytes unchanged. After `finish` the file is `complete` with `runs` and `summary`, and the folder holds only that file. | R-003, D6, D9 | UF-004 |
| TC-016 | P1 | Hand-built rows: none reported usage; two failed with the same reason text and one with another | `summarise(rows)` | Token averages are null, other averages are numbers; `failure_reasons` counts by exact text; passed rows add no reason | R-005, R-007 | UF-005 |
| TC-017 | P1 | Profiles with `base_url` of `""`, `http://localhost:11434/v1`, and `https://u:p@api.example.com/v1?key=1` | `public_profile(profile)` | Keys are exactly the 8 of R-011; no `api_key`; results `""`, unchanged, `https://api.example.com/v1` | R-008, R-011, D3 | UF-006 |
| TC-019 | P1 | `subprocess.run` patched to return: a clean tree; a tree with changes; a non-zero exit; `FileNotFoundError` | `code_version(root)` | `{commit: "<hash>", dirty: false}`; `dirty: true`; nulls; nulls | R-011, D8 | UF-007 |
| TC-SEC-003 | P0 | Start time 2026-12-06 19:30; model ids `qwen2.5:14b` and `../x/y`; profile name `a/b` | `scorecard_path(folder, profile, started)` | First is exactly `20261206-1930-local-qwen2.5-14b.json`. Every result resolves to a direct child of `folder` and its name holds only `A-Za-z0-9.-`. | R-003 (SC-002) | UF-006 |

## Manual case

| TC | Pri | Given | When | Then | Why manual |
|----|-----|-------|------|------|-----------|
| TC-M01 | P1 | The build is merged; Anthropic credentials are set | The user runs `harness --model claude eval --repeat 3` (or `sonnet`) | A complete scorecard with 15 rows over 5 question ids, real token counts and a commit hash; the user reviews and commits it | Needs a paid, real model; it is the spec's success metric and the user's step after the build. Not assigned to a task. |

---

## Golden coverage

Every scripted "right answer" uses the question's own `expected_sql`, so the golden assertions (`row.expected`, `row.passed`, `row.failure_reason`) are checked for all five.

| Golden case | Category | Cited by | Note |
|---|---|---|---|
| GD-001 `emea-march` | happy | TC-001, TC-005, TC-006 | |
| GD-002 `completed-orders-jan` | happy | TC-001, TC-005 | exact count, tolerance 0 |
| GD-003 `online-share-april` | happy | TC-001 | |
| GD-004 `emea-change` | edge | TC-001, TC-007 | |
| GD-005 `emea-driver` | edge | TC-001 | The either-sign rule is already covered by the existing `test_abs_compare_accepts_either_sign`. |

How a real model does on these five is not an automated test: that is TC-M01 and the later eval-plan phase.

## Failure categories

| Category | Cases | Note |
|---|---|---|
| Validation | TC-002, TC-008 | bad `--repeat`, unknown `--only` |
| Not found | TC-011 | missing warehouse |
| Conflict | TC-004, TC-015 | name clash |
| External service | TC-003, TC-005 (model down), TC-018, TC-019 (git) | |
| Data integrity | TC-006, TC-016, TC-SEC-003 | null usage, odd characters in names |
| Interrupted | TC-010 | crash mid-eval |
| Flag interaction | TC-013 | `recover_text_tool_calls` |
| Permission, rate limiting, approval, observability | — | Not applicable: single-user local tool, no service |
| Performance | — | No case. The spec's "suite under 5 seconds" is read from the pytest timing in verify. |

## Security callout coverage

| Callout | Cases | Status |
|---|---|---|
| SC-001 secrets in committed files | TC-SEC-001, TC-SEC-002, TC-017 | Covered |
| SC-002 file name and path | TC-SEC-003, TC-004, TC-015 | Covered |
| SC-003 cost of `--repeat` | TC-002 (lower bound), TC-001 step 3 (planned-runs line, P-3) | No upper bound: open question |
| SC-004 over-reading a small baseline | TC-005 (counts k/N beside the fraction) | The scorecard has no "graded on the headline number only" note: open question |
| LLM01–LLM10 | — | The feature adds no prompt, tool or model input (spec §11b, all "No Concern" or "N/A" except the two above). No injection cases apply. T-001 carries a criterion that the system prompt is untouched. |

## Traceability

### Requirements

| Requirement | Cases | Coverage |
|---|---|---|
| R-001 | TC-012, TC-013 | Full |
| R-002 | TC-001, TC-002, TC-007, TC-008 | Full |
| R-003 | TC-001, TC-004, TC-015, TC-SEC-003, TC-011 | Full |
| R-004 | TC-005, TC-007, TC-001 | Full |
| R-005 | TC-005, TC-016 | Full |
| R-006 | TC-003, TC-005 | Full |
| R-007 | TC-006, TC-016 | Full |
| R-008 | TC-SEC-001, TC-017 | Full |
| R-009 | TC-005 | Full |
| R-010 | TC-001 (exit 0), TC-003 (exit 1) | Full |
| R-011 | TC-009, TC-017, TC-018, TC-019 | Full |
| R-012 | TC-014, TC-003 | Full |

### Design decisions

| Decision | Cases |
|---|---|
| D1 run measurements on `RunResult` | TC-012, TC-013 |
| D2 trace label `-r<N>` | TC-014, TC-003, TC-001 |
| D3 `base_url` cleaned | TC-017, TC-SEC-001 |
| D4 parser refuses `--repeat` below 1 | TC-002 |
| D5 `schema_version`, `started_at` | TC-009, TC-015 |
| D6 `harness/scorecard.py` owns the scorecard | TC-015, TC-016, TC-SEC-003 (they import it) |
| D7 tests patch `harness.app.open_session` | TC-001, TC-003, TC-005 and every integration case |
| D8 `commit` and `dirty`, nulls without git | TC-018, TC-019 |
| D9 claim before the first run | TC-004, TC-010, TC-015 |
| D10 no secrets in traces | TC-SEC-002 |

### User flows

| Flow | Cases |
|---|---|
| UF-001 | TC-001, TC-005, TC-009, TC-012, TC-013, TC-014 |
| UF-002 | TC-007, TC-008 |
| UF-003 | TC-002 |
| UF-004 | TC-004, TC-015 |
| UF-005 | TC-003, TC-005, TC-006, TC-016 |
| UF-006 | TC-SEC-001, TC-SEC-002, TC-SEC-003, TC-017 |
| UF-007 | TC-010, TC-011, TC-018, TC-019 |

## E2E Case Registry

| E2E ID | Title | Priority | User flow | Task | Test file |
|--------|-------|----------|-----------|------|-----------|
| E2E-001 | Eval with repeats writes a complete scorecard | P0 | UF-001 | T-004 | pending |
| E2E-002 | A repeat below 1 is refused before anything runs | P0 | UF-003 | T-004 | pending |
| E2E-003 | Failing runs become failed rows and the eval finishes | P0 | UF-005 | T-004 | pending |
| E2E-004 | An existing scorecard is never overwritten | P0 | UF-004 | T-003 | pending |

## Coverage Gaps

| Gap | Reason | Recommendation |
|-----|--------|----------------|
| No upper bound on `--repeat` | Neither spec nor design sets one | Open question for the user; P-3's printed run count is the only guard |
| Ctrl-C mid-eval | Not driven in a test; TC-010 covers the same path with an exception | Accept (Q7) |
| The system prompt stays unchanged | A snapshot test would only copy the prompt | Checked in review; criterion on T-001 |
| Real model results | Needs a paid model | TC-M01 after merge |

## Amendments approved in the plan phase (2026-12-06, user: "Accept and approve")

These override anything above or in the spec that disagrees.

- **A1 File name has seconds**: `evals/results/<YYYYmmdd-HHMMSS>-<profile>-<model>.json` (was `HHMM`), so a rerun in the same minute is not refused.
- **A2 `graded_on`**: the setup record holds `"graded_on": "headline_value"`.
- **A3 No upper bound on `--repeat`**; one line before the first run prints the run count, profile and model (P-3).
- **A4 Empty selection** (unknown `--only`): error before the claim, no file written (P-1).
- **A5 Claim order**: all expected values are computed before the file is claimed (P-2).
- `.gitignore` needs no change.
