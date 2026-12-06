# Compare command - Test Plan

Date: 2026-12-07 · Inputs: [feature-spec.md](feature-spec.md), [technical-design.md](technical-design.md), [user-flows.md](user-flows.md)

## TL;DR

- **What the tests prove**: the numbers printed are the scorecards' own, every unfair pair is refused with one line, nothing is claimed about better or worse, and the command runs with no config, key, git or file written.
- **23 cases**: 12 unit, 5 integration, 5 end-to-end (command line), 1 manual. 22 automated with pytest. By priority: 18 P0, 5 P1.
- **End-to-end means `main()` in-process** with `sys.argv` patched. No UI, so no Playwright cases. No model is called, so there is no paid case.
- **Highest risks**: a mismatched pair let through (TC-010 to TC-015); a small difference read as a verdict (TC-007); escape sequences or a wrong file's contents reaching the terminal (TC-009, TC-020, TC-021).
- **Not tested**: a changed tolerance or question wording under the same ids (not recorded in a schema 1 scorecard; spec §9).

## Overview

| Field | Value |
|:------|:------|
| **Stack** | backend (Python, pytest). Every case is on this stack. |
| **Suite today** | 125 passing (run 2026-12-07); must stay green after every task |
| **Records involved** | None, so the access and content-policy matrix does not apply |
| **Security review** | Skipped. Spec callouts SC-001 and SC-002 are covered below. |
| **Golden data** | None: not an AI feature. No `GD-` case. |

### How the tests reach the code

- **Scorecards** (D5): a helper in `tests/test_compare.py` builds each file under `tmp_path` with `scorecard.claim` and `scorecard.finish` from `RunRow`s and a hand-built setup dict holding all six setup keys (`profile` with the eight public fields, `limits`, `repeat`, `question_ids`, `graded_on`, `code`). Never `setup_record` (it runs git). An incomplete scorecard is a `claim` with no `finish`.
- **Refusal inputs**: the built file is loaded, one field changed, and written back; or plain text is written for the not-JSON cases.
- **Command line**: `monkeypatch.setattr("sys.argv", ["harness", "compare", old, new])`, `main()`, then `capsys`. `monkeypatch.chdir(tmp_path)` where the working folder matters.
- **Never**: `evals/results/`, `runs/`, the real environment, git, a network or a model.

## Test Summary

| Priority | Unit | Integration | E2E (CLI) | Manual | Total |
|----------|------|-------------|-----------|--------|-------|
| P0 | 10 | 4 | 4 | 0 | 18 |
| P1 | 2 | 1 | 1 | 1 | 5 |
| **Total** | **12** | **5** | **5** | **1** | **23** |

## Test cases

| ID | Level | Pri | Case | Expected | Covers | Task |
|----|-------|-----|------|----------|--------|------|
| TC-001 | Integration | P0 | Two scorecards over two questions, new's `question_ids` in the other order; `emea-march` 1/2, avg steps 4.0 in old and 2/2, 3.0 in new; `compare(read_scorecard(old), read_scorecard(new))` | Data, not text: questions in old's order; `emea-march` passes (1, 2) and (2, 2), change +50.0, steps 4.0, 3.0, -1.0; tokens and seconds old, new, difference equal to the two `summary` values; overall equals `summary.overall` on each side | R-001, R-002, D1, D3, D5 | T-001 |
| TC-002 | E2E | P0 | `main()` `compare old new` in a folder with no `harness.toml` | Returns 0; stdout names both files and has the `emea-march` line with `1/2`, `2/2`, `+50`, `4.0`, `3.0`, `-1.0` and an `overall` line; stderr empty; the folder's file list and both files' bytes are unchanged | R-001, R-002, R-006, D2, D6, I-7, UF-001 | T-001 |
| TC-003 | E2E | P0 | `main()` with `load_config` and `subprocess.run` patched to raise, parametrized: no config file; `--config` to a file whose default profile names an unset key variable; `--model nosuch --model-id x` | Returns 0 with the comparison each time | R-006, D2, UF-005 | T-001 |
| TC-004 | Unit | P0 | The four steps called directly with `os.environ.get` and `os.getenv` raising; the source text of `harness/compare.py` | A rendered comparison; the source names none of `os`, `subprocess`, `environ`, `load_config` | R-006, P-4 | T-001 |
| TC-005 | Integration | P1 | The same file given twice | Every change and difference is zero; exit 0 through `main()` | R-001, Q14 | T-001 |
| TC-006 | Integration | P0 | Old with no usage on any run (null token averages), new averaging 1200 input tokens; then null on both sides | Data: old value `None`, difference `None`. Text: that figure shows `n/a`, `1,200`, `n/a`; never `0` for the null side | R-004, P-5 | T-001 |
| TC-007 | Unit | P0 | `render` of a comparison where new passed fewer runs; and one with repeat 3 against 2 | No word from the list (regression, regressed, improved, improvement, better, worse, significant) in any case; the last line is the caution line with the run counts, naming both when they differ | R-003, I-7, P-6 | T-001 |
| TC-008 | E2E | P1 | `main()` `compare` with one path only | Parser error, exit code 2, usage on stderr, `load_config` not called | D2, §7a #2 | T-001 |
| TC-009 | Unit | P0 | `read_scorecard` (parametrized): missing path; a folder; text that is not JSON and holds `TOKEN=do-not-print`; `[]`; bytes that are not UTF-8; `setup.graded_on` removed; `summary` removed; one question's `per_question` entry removed | `CompareError` (a `ValueError`) each time; the message has the path and the reason (the design's wording; the field name where one is missing); `do-not-print` is in no message | R-005 a, SC-002, D1, P-7 | T-002 |
| TC-010 | Unit | P0 | A scorecard that was claimed and never finished | Message names the file, `status: incomplete` and that the eval stopped early; not "is missing 'runs'" | R-005 b, P-2, ADR 0001 | T-002 |
| TC-011 | Unit | P0 | `schema_version` 2 in a complete file; and 2 in an unfinished one | Message names the file and the version in both; version is checked before status | R-005 c, P-2 | T-002 |
| TC-012 | Unit | P0 | `check_comparable`: old over five questions, new over `emea-march` only; ids on both sides only; the same ids in another order | The four missing ids listed as only in old; both lists when both differ; the reordered pair is accepted | R-005 d | T-002 |
| TC-013 | Unit | P0 | `graded_on` `headline_value` against `explanation` | Refused; both values in the message | R-005 e | T-002 |
| TC-014 | Unit | P0 | One question's `expected` is 399971.0 in old and 399972.0 in new | Refused; the question id and both values in the message; equal values pass | R-005 f, P-3 | T-002 |
| TC-015 | E2E | P0 | `main()` for each refusal (parametrized: not found, not JSON, unfinished, other version, different questions, different `graded_on`, different `expected`), the bad file as old and as new | Returns 2; stderr is exactly one line starting `harness: error: `; stdout is empty; no `Traceback`; no file written | R-005, D2, UF-002, UF-003 | T-002 |
| TC-016 | Integration | P0 | Old on `claude` / `anthropic`, new on `gemini` / `openai_compatible` with another `effort` | Header shows each side's name and model; Notices lists `name`, `provider`, `model` and `effort` with old and new values; the table is printed, exit 0 | R-007, P-1 | T-003 |
| TC-017 | Unit | P0 | Notices (parametrized): `max_steps` 20 against 8; `repeat` 3 against 2; different commits; `dirty` true on old, then on new; commit null on a side | One notice each, naming the field or the side and both values; `compare` still returns the full table | R-007, UF-004 | T-003 |
| TC-018 | Unit | P1 | Identical setups | Notices is the single line `setups match` | R-007, P-1 | T-003 |
| TC-019 | Integration | P0 | `emea-driver` fails twice with `wrong number` in old and once with the step-budget text in new; another question passes every run; `server down` and `Server down` on one side | Under `emea-driver`: `wrong number` 2 and 0, step budget 0 and 1; overall counts equal each `summary.failure_reasons`; the passing question has no reason lines; the two spellings are separate lines | R-008, D3 | T-003 |
| TC-020 | Unit | P0 | A 500-character failure reason holding `\x1b[31m`; two reasons that differ only after character 120; a profile name, model and question id holding control characters | No escape character anywhere in the text; `?` in its place; each reason line at most 120 characters of reason; the two long reasons are counted as two lines | D4, R-008, SC-001 | T-003 |
| TC-021 | E2E | P0 | `main()` on refusals whose quoted values hold `\x1b[2J`: a `status`, a question id on one side only, a `graded_on` | Returns 2; the one stderr line holds no escape character | D4, SC-001, UF-006 | T-003 |
| TC-022 | Unit | P1 | README text and the `harness/__main__.py` docstring | README shows `harness compare <old> <new>`, a sentence on what is refused and one saying the output claims nothing about better, worse or chance; the docstring names `compare` | R-009, D6 | T-003 |
| TC-M01 | Manual | P1 | The user runs `compare` on two of their own scorecards (below) | The numbers match the two files' summaries | G-1, spec §6 | T-003 (hand-off) |

R-009's "all tests offline" and I-4 are also covered by the whole suite passing after each task with no network: the 125 existing tests include `init-data`, `ask` and `eval` loading the config first (`tests/test_api_key_env.py`, `tests/test_eval_cli.py`). No existing test or helper needs a change.

## Manual case TC-M01

**Who:** the user. Free and offline; an agent may run the same command on scorecards built under a temporary folder for verify, but does not open `evals/results/`.

```bash
.venv/bin/python -m harness compare evals/results/<old>.json evals/results/<new>.json
```

**Pass:** exit 0; each question's `k/N` and averages match the two files' `summary`; a pair from different question sets (for example one made with `--only`) is refused with one line.

## Traceability

| Item | Cases |
|---|---|
| R-001 | TC-001, TC-002, TC-005 |
| R-002 | TC-001, TC-002 |
| R-003 | TC-007 |
| R-004 | TC-006 |
| R-005 | a: TC-009 · b: TC-010 · c: TC-011 · d: TC-012 · e: TC-013 · f: TC-014 · all through `main()`: TC-015 |
| R-006 | TC-002, TC-003, TC-004 |
| R-007 | TC-016, TC-017, TC-018 |
| R-008 | TC-019, TC-020 |
| R-009 | TC-022, whole suite offline |
| Q-A (exit 0 when printed) | TC-002, TC-007, TC-017 · Q-B (plain text): TC-002 |
| D1 | TC-001, TC-009 · D2: TC-002, TC-003, TC-008, TC-015 · D3: TC-001, TC-019 · D4: TC-020, TC-021 · D5: every case (the helper) · D6: TC-002, TC-022 |
| P-1 | TC-016, TC-018 · P-2: TC-010, TC-011 · P-3: TC-014 · P-4: TC-004 · P-5: TC-006 · P-6: TC-007 · P-7: TC-009 |
| SC-001 | TC-020, TC-021 · SC-002: TC-009, TC-015 |
| I-4 | existing suite · I-7: TC-002, TC-007 |
