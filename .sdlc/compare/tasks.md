# Compare command - Task Breakdown

Date: 2026-12-07 · Inputs: [technical-design.md](technical-design.md), [user-flows.md](user-flows.md), [test-plan.md](test-plan.md)

## TL;DR

- **3 tasks**, all small. **T-001 is the tracer bullet**: `harness compare old new` prints a real comparison end to end, with no config or key.
- **Critical path**: T-001 → T-002 → T-003 → the user's own run (TC-M01).
- **Most risk**: T-002 (a refusal that is missed lets a wrong comparison through) and the size of `harness/compare.py` (the design says about 150 lines; the limit is 300).
- Each task is test-first and leaves the suite green (125 today). All tests offline; no model is ever called.

## Dependency Graph

```mermaid
graph LR
    T001[T-001 comparison end to end] --> T002[T-002 refusals]
    T002 --> T003[T-003 notices, failure reasons, cleaning, README]
    T003 --> M[TC-M01 user's run]
```

## Task List

| ID | Title | Blocked by | Complexity | Status |
|----|-------|-----------|-----------|--------|
| T-001 | `harness compare old new` prints the table for two comparable scorecards, with no config or key | None | M | done |
| T-002 | A file or pair that cannot be compared fairly is refused with one line, exit 2 | T-001 | S | pending |
| T-003 | Setup notices, failure reasons, cleaned text and the README | T-001, T-002 | M | pending |

T-002 needs T-001's module, reader and `main()` branch. T-003 comes last because its cleaning also covers the refusal messages T-002 writes; the feature is not done, and the README does not offer the command, until T-003.

## Rules for every task

- Write the listed tests first, see them fail, then make them pass. The whole suite stays green; no existing test or assertion changes (I-1).
- Code limits: functions ≤ 40 lines, files ≤ 300, nesting ≤ 3, complexity ≤ 10, ≤ 4 parameters. `render` is one helper per block.
- Tests build scorecards with `scorecard.claim`, `finish` and `RunRow` under `tmp_path` with a hand-built setup dict (D5). Never `setup_record`, `evals/results/`, `runs/`, the real environment, git or a network.
- Hard stops (goal contract): no paid call, no key read, no change to an approved requirement or decision, no git beyond SA-1, checkpoint after each task.
- No new dependency. `harness/scorecard.py`, `harness/evals.py` and `harness/config.py` are not changed. `harness/compare.py` imports only `json` and `pathlib`.
- Errors stay visible: `main()` catches `CompareError` only; `read_scorecard` turns only `OSError` and `ValueError` from reading and parsing into `CompareError`.

---

## T-001: `harness compare old new` prints the table

**Covers:** R-001, R-002, R-003, R-004, R-006, Q-A, Q-B, D1, D2, D3, D5, D6, P-4, P-5, P-6 · **Flows:** UF-001, UF-005 · **Tests:** TC-001 to TC-008

**Files**

| File | Change |
|---|---|
| `tests/test_compare.py` (new) | The scorecard-building helper; TC-001 to TC-008 |
| `harness/compare.py` (new) | `CompareError(ValueError)`; `read_scorecard(path)` (reads and parses; its checks arrive in T-002); `check_comparable(old, new)` (a stub that accepts, filled in T-002); `compare(old, new)` returning plain data from each `summary`; `render(comparison)`: header, table, caution line |
| `harness/__main__.py` | `compare` sub-command with `old` and `new` paths; `main()` handles it before `load_config`, catching `CompareError` → `harness: error: <message>` on stderr, return 2; a comment says why it comes first (R-006) |

**Acceptance criteria**

- [ ] `compare` returns, per question in old's order and overall, the passes and totals of both sides, the change in points worked out from the counts, and old, new and difference for steps, input tokens, output tokens and seconds.
- [ ] A null token average is `None` in the data and `n/a` in the text, for the value and its difference.
- [ ] The text names both files, uses no verdict word and ends with the caution line carrying the run counts.
- [ ] `main()` returns 0 with no `harness.toml`, with an unset key variable and with unknown `--model`; `load_config` and `subprocess.run` are never called; no file is created or changed.
- [ ] The 125 existing tests pass unchanged.

## T-002: An unfair file or pair is refused with one line

**Covers:** R-005 (a–f), SC-002, D1, D2, P-2, P-3, P-7 · **Flows:** UF-002, UF-003 · **Tests:** TC-009 to TC-015

**Files**

| File | Change |
|---|---|
| `tests/test_compare.py` | TC-009 to TC-015 |
| `harness/compare.py` | `read_scorecard`: the checks in P-2's order, with the design's messages; `check_comparable`: question sets, `graded_on`, then each question's `expected` |

**Acceptance criteria**

- [ ] Each of the six refusal kinds raises `CompareError` with the design's message, naming the file (or the pair) and the reason.
- [ ] A claimed, unfinished scorecard is reported as not complete, and another `schema_version` as unsupported, before any missing field.
- [ ] Different question sets list the ids on one side only; the same ids in another order are accepted.
- [ ] Through `main()`: exit 2, one stderr line starting `harness: error: `, empty stdout, no traceback, nothing from a wrong file's contents.

## T-003: Setup notices, failure reasons, cleaned text and the README

**Covers:** R-007, R-008, R-009, SC-001, D4, D6, P-1 · **Flows:** UF-004, UF-006 · **Tests:** TC-016 to TC-022; hands over TC-M01

**Files**

| File | Change |
|---|---|
| `tests/test_compare.py` | TC-016 to TC-022 |
| `harness/compare.py` | Notices from the two setups (P-1); failure-reason counts, overall from `summary.failure_reasons` and per question from `runs`; one cleaning helper applied to every string from a file, in `render` and in refusal messages; reasons cut to 120 characters after counting |
| `harness/__main__.py` | Module docstring names `compare` |
| `README.md` | "Compare two scorecards": the command, what it shows, what it refuses, that it claims nothing about better, worse or chance |

**Acceptance criteria**

- [ ] Each differing profile field, limit, repeat and commit, a `dirty` side and an unknown commit give one notice; identical setups give `setups match`; the table is printed either way with exit 0.
- [ ] Failure reasons show a count per side, overall and under each question with a failed run; exact-text match; none under a question that always passed.
- [ ] No non-printable character from a file reaches stdout or stderr; long reasons are cut to 120 characters and still counted by their full text.
- [ ] README and docstring show the command. `harness/compare.py` is under 300 lines.
- [ ] The checkpoint message gives the user TC-M01's command. Verify uses scorecards built under a temporary folder, not `evals/results/`.

**Notes:** if `harness/compare.py` nears 300 lines, stop and report rather than split it without a decision; the design names one module (D1).

---

## Coverage check

Every automated case belongs to exactly one task: T-001 has TC-001 to TC-008; T-002 has TC-009 to TC-015; T-003 has TC-016 to TC-022 and hands over TC-M01. R-001 to R-009, Q-A, Q-B, D1 to D6, SC-001 and SC-002 each map to a task and at least one case (test-plan.md, Traceability).
