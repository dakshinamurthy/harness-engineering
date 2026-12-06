# Code Review: Eval baseline

Date: 2026-12-06 · Branch: `feature/eval-baseline` (b762465) vs `main` · Reviewer model: Opus 5.5 (independent sandbox) · Stack: backend (Python, pytest)

## TL;DR

- **Request Changes.** The finding that matters most: a model-server outage writes the full `base_url`, including any `user:password@` or `?key=` credentials, into the scorecard's `failure_reason` and the summary's `failure_reasons`. It also writes it into the trace. This breaks R-008 and the user's rule that no secret reaches a scorecard or trace. I reproduced it.
- Counts: Critical 0 · Major 3 · Minor 1 · Nit 2.
- Before the next phase: remove credentials from the outage message (F1). Treat a non-numeric `headline_value` as a rejected answer, not a crash (F2). Stop counting untracked scorecards as uncommitted code (F3).

## Verdict: Request Changes

## Summary

The build follows the design closely. `RunResult` gains its four counters, `scorecard.py` is a small, deep module, the scorecard is claimed before any model call and completed atomically, and amendments A1–A5 are all implemented. All 76 tests pass offline, and every function and file is within the code limits (largest: `AgentRun.run`, 19 lines, cyclomatic complexity 10, nesting 3). The `Decimal` fix in `numbers_in` is correct and tested. I found three real defects. Two of them can put a secret into a committed file or throw away a paid eval, and the current tests can't catch them because every secret test only covers a run that succeeds.

## Findings

| # | Severity | Category | File | Line | Finding | Suggestion |
|---|----------|----------|------|------|---------|------------|
| 1 | Major | Security (R-008, SC-001, CWE-532) · Stack: backend | `harness/models/openai_compatible_model.py` (reaches `harness/evals.py:61-64`, `harness/scorecard.py:93`, the trace's `run_failed`/`run_end`) | 75 | `ModelUnavailable(f"Can't reach {self.profile.base_url}. …")` carries the raw `base_url`. The loop puts it in `result.reason` (`loop.py:63-64`), which becomes the row's `failure_reason` and a key of `summary.failure_reasons`. It is also written into the trace. **Reproduced:** with `base_url="http://user:pw@host:1/v1?token=abc"` and the server down, the scorecard contains `pw@` and `token=abc`, and so does the trace. The real adapter's message is exactly `Can't reach http://user:sk-SECRET@127.0.0.1:9/v1?api_key=sk-Q. Is the local server running?`. TC-SEC-001 misses this because it only scripts a passing run. | Build the message from the cleaned URL. Make `_without_credentials` public, or have the adapter use `public_profile(profile)["base_url"]`. Add a TC-SEC test that uses the real adapter's message, or patches `client.chat.completions.create` to raise `APIConnectionError` with a credentialed `base_url`, and asserts that neither the scorecard text nor the trace text contains the credentials. Severity: the security floor would make credentials in error messages Critical. I rated it Major because no configured profile has credentials in `base_url` today (Ollama on localhost) and exposure is personal. Raise it to Critical if a hosted gateway profile is added before this is fixed. |
| 2 | Major | Correctness (R-006) · Stack: backend | `harness/loop.py` | 145 | `_evidence_problem` calls `float(answer["headline_value"])` unguarded, and `argument_problem` only checks that keys are present. Scenario: a local model submits `"headline_value": "399,971.56"` (or `"about 400k"`). The ValueError escapes `run_agent`, `ask` and `run_evals`, and the eval stops. The scorecard stays `incomplete` with **no rows**, so every run already paid for is lost. **Reproduced** with a scripted run: `ValueError: could not convert string to float`, card status `incomplete`. The code predates this feature, but R-006 ("a failed run never stops the eval… the scorecard is still written") now depends on it. | When `float()` fails, return the problem `"headline_value must be a number, got …"` so the attempt counts as a rejected answer and the run fails against its submit budget. Add a loop test and an eval test. The fix touches the guardrail area that the goal contract lists as a non-goal, so get the user's OK first. |
| 3 | Major | Correctness (R-011, D8) · Stack: backend | `harness/scorecard.py` | 73 | `git status --porcelain` counts untracked files, and `evals/results/` is deliberately not git-ignored. After the first eval, the uncommitted scorecard (or an `incomplete` file left by a crash) makes **every later eval record `"dirty": true`**, even when the code is clean. **Reproduced** in a scratch repo: a clean tree gives `dirty: False`, and after one scorecard file in `evals/results/` it gives `dirty: True`. In the planned workflow (Claude baseline, then a local model), the second scorecard misdescribes its code. TC-019's fake git returns `?? notes.txt` and expects `dirty: True`, so the test enforces this behaviour. | Use `git status --porcelain --untracked-files=no`, or at least exclude `evals/results/`. Change TC-019 so that an untracked scorecard is not dirty but a modified `harness/*.py` is. |
| 4 | Minor | Correctness (R-012) · Stack: backend | `harness/trace.py` | 15-18 | The trace slug is cut to 40 characters, so two *different* golden questions that share their first 40 characters get the same name in the same second with the same `r<N>`. Both runs then append to one file, and two rows name the same trace. This is the scenario R-012 is meant to prevent, made possible by a fast `ModelUnavailable`. It can't happen with today's five questions, but nothing guards it when the golden set grows. | Pass the question id into the label (`f"{question['id']}-r{repeat}"`) in `grade_one`. The id is unique, and the change is one line. |
| 5 | Nit | Test traceability · Stack: backend | `tests/test_loop.py`, `tests/test_trace.py` | 103-125; 26-68 | The tests for TC-012, TC-013, TC-014, TC-017 and TC-SEC-002 exist and pass, but they don't name their TC ids, unlike the other test files. | Add the `# TC-…` comments. |
| 6 | Nit | Security hardening (D3) · Stack: backend | `harness/config.py` | 84-87 | `_without_credentials` keeps the URL fragment, so `https://gw/v1#key=…` is recorded unchanged. | Also set `fragment=""`. |

### Severity Definitions
- **Critical**: Must fix before merging. Security issue, data loss risk, or broken functionality.
- **Major**: Should fix. Significant quality concern, missing test coverage, or performance risk.
- **Minor**: Nice to fix. Style issue, minor improvement, or documentation gap.
- **Nit**: Optional. Cosmetic or preference-based suggestion.

### Checked and fine

- **Readable-code limits:** I checked them with an AST pass over the changed files. Every function is 40 lines or less, every file 300 lines or less (`scorecard.py` 143, `loop.py` 162), nesting is 3 or less, complexity is 10 or less, and no function takes more than 4 parameters. There are no `limit:` exemptions. Helpers (`_failure_reason`, `_print_row`, `_run_all`, `_git`, `_as_text`) are named steps, not indirection layers. Comments explain why and cite D-/SC-/A- ids. No exception is swallowed: `code_version` catches only `FileNotFoundError` and `CalledProcessError`, as D8 says.
- **Path safety (SC-002):** `_safe` plus the resolved-parent check, the planted-symlink refusal and `open("x")`. `".."` as a name becomes part of a single file-name component and is harmless.
- **The `Decimal` fix (b762465):** `numbers_in` now counts `Decimal` and still excludes `bool`. The preview path serialises `Decimal` through `default=str`, and `expected_value` casts to `float`, so a scorecard never holds a `Decimal`. The test covers DECIMAL evidence and the bool exclusion.
- **A1–A5:** the file name has seconds; `graded_on` is recorded; there is no upper bound on `--repeat` and a run-count line is printed; an unknown `--only` fails before the claim; expected values are computed before the claim.
- **Architecture:** there is no `docs/architecture.md`. The README's layer table is the project's map, and it gains `scorecard.py`. The code matches ADR 0001: claim first, `status`, `schema_version`.
- **I-1 / I-2 / I-5:** no existing test was weakened, all tests are offline, and no dependency was added.

### [META] Meta-review

- **False negatives:** my first pass on the secret checks covered `setup.profile` and `run_start`, and those passed. I then followed every string that reaches `failure_reason` and the trace, which surfaced F1. The same question of whether a passing check only exercises the happy path led to F2 (`float()` on model output) and F3 (what `git status` actually counts).
- **False positives:** I dropped a candidate finding that `started_at` and the file-name stamp can differ, because the user already accepted it. I also dropped the traceback on a name clash or unknown `--only` (accepted) and the unrounded `expected` (accepted). An Anthropic `401` message may include an OpenAI-style masked key suffix. That reveals 4 characters at most, and the Anthropic adapter's messages hold no URL, so it is not raised.
- **Gaps:** I reviewed every changed file under `harness/`, `tests/` and `README.md`. The `.sdlc/` artifacts and `verify/run-1/` evidence were read as inputs, not reviewed as code.

## Coverage Assessment

### Requirements Coverage
| Requirement | Covered by Tests | Covered by Code | Gap |
|-------------|:----------------:|:---------------:|-----|
| R-001 | Yes | Yes | — |
| R-002 | Yes | Yes | — |
| R-003 | Yes | Yes | Name has seconds (A1). |
| R-004 | Yes | Yes | — |
| R-005 | Yes | Yes | — |
| R-006 | Partly | Partly | A non-numeric `headline_value` crashes the eval (F2). |
| R-007 | Yes | Yes | — |
| R-008 | Partly | **No** | Credentials in `base_url` reach `failure_reason` (F1); no test with a failing run. |
| R-009 | Yes | Yes | — |
| R-010 | Yes | Yes | — |
| R-011 | Yes (fake git) | Partly | `dirty` is wrong once a scorecard is untracked (F3). |
| R-012 | Yes | Yes | Holds per question; a slug clash across questions is possible (F4). |

### Test Plan Coverage
| Test Case | Has Test | Test Passes | Notes |
|-----------|:--------:|:-----------:|-------|
| TC-001 | Yes | Yes | `test_eval_cli.py:76` |
| TC-002 | Yes | Yes | `test_eval_cli.py:105,118` |
| TC-003 | Yes | Yes | `test_eval_cli.py:127` |
| TC-004 | Yes | Yes | `test_eval_scorecard.py:195` |
| TC-005 | Yes | Yes | Hard-coded expected averages (320, 2.833) as well as recomputed ones. |
| TC-006 | Yes | Yes | |
| TC-007 | Yes | Yes | |
| TC-008 | Yes | Yes | |
| TC-009 | Yes | Yes | |
| TC-010 | Yes | Yes | |
| TC-011 | Yes | Yes | |
| TC-012 | Yes | Yes | `test_loop.py:103`, unlabelled (F5) |
| TC-013 | Yes | Yes | `test_loop.py:113`, unlabelled |
| TC-014 | Yes | Yes | `test_trace.py:26`, unlabelled |
| TC-015 | Yes | Yes | |
| TC-016 | Yes | Yes | |
| TC-017 | Yes | Yes | `test_trace.py:40`, unlabelled |
| TC-018 | Yes | Yes | |
| TC-019 | Yes | Yes | Expects an untracked file to mean dirty (F3). |
| TC-SEC-001 | Yes | Yes | Passing run only; misses F1. |
| TC-SEC-002 | Yes | Yes | `run_start` line only; the `run_failed` line leaks (F1). |
| TC-SEC-003 | Yes | Yes | |
| TC-M01 | No | N/A | Manual: real Claude baseline after merge (accepted gap). |

## Verdict Rationale

There are no Critical findings, and there are three Major ones, so the verdict is **Request Changes**. F1 breaks an explicit P0 security requirement (R-008) that the user singled out. F2 breaks R-006 and can lose a whole paid eval. F3 makes the setup record misdescribe the code in the normal two-baseline workflow. Each needs a small fix and one or two tests. Verification status: verify run 1 passed its smoke flow on the "model unavailable" path. There is no CI and no run against a real model; the user accepted both gaps. This is an AI feature, but `evals/eval-plan.md` and `eval-report.md` were deferred by the user, so I didn't assess eval thresholds. `security-review.md` was skipped (personal exposure), so there were no security-review findings to trace.

## Hand-off to PR Plan

### Suggested PR Groupings

| Suggested PR | Rationale | Files (representative) | Related Tasks | Notes for Reviewer |
|--------------|-----------|------------------------|---------------|--------------------|
| Group A: Eval baseline scorecards | One concern, about 600 changed lines including tests; the tasks build on each other | `harness/loop.py`, `harness/scorecard.py`, `harness/evals.py`, `harness/config.py`, `harness/trace.py`, `harness/app.py`, `harness/__main__.py`, `tests/*`, `README.md`, `docs/adr/0001-*.md` | T-001–T-005 | Land after F1–F3 are fixed. |
| Group B: Evidence counts DECIMAL results | Separate bug fix the user asked for, outside the task list | `harness/checks.py`, `tests/test_guardrails_and_checks.py` | — | Independent. It can be its own PR or ride with Group A. |

### Cross-PR Concerns

- **Migrations & data backfills**: none.
- **API contracts**: the scorecard JSON (`schema_version: 1`) is the contract a future compare command reads (ADR 0001).
- **Feature-flag staging**: none. `harness eval` without `--repeat` behaves as before, plus the scorecard file.

### Files Out of Scope for PRs

- `.sdlc/eval-baseline/verify/run-1/scorecard.json`: smoke evidence, not a baseline. Keep it only as verify evidence.
