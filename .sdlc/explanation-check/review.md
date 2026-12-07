# Code Review: Explanation check

Reviewed: `feature/explanation-check` at 39dddc0 against main 32d16f3 (`git diff main HEAD`), by an independent reviewer that did not write the code. No product code, test or git state was changed. Probe scripts were kept outside the repo, in `/private/tmp/claude-501/s/073963734806/scratchpad/review-explanation-check/`.

## TL;DR

- **Verdict: Request Changes.** One major finding: a figure the model copies exactly from the run_sql preview is rejected when the cell is a float below about 0.1. The preview rounds floats to 2 decimals (`tools.py:78`), and amendment A2's 5% condition (`answer_figures.py:158`) then refuses the copied value: a cell of 0.012 shown as `0.01` rejects both `0.01` and `1%`. This is the false rejection the spec calls its main risk, and it contradicts spec §7a #7.
- Counts: 0 critical, 1 major, 5 minor, 7 notes.
- Before merge: fix M-1 and add a golden accept case for it. Decide on minors m-1 to m-5 (fix them, or record them as limits). The user's real-model run (TC-M01) is still outstanding.

## Verdict: Request Changes

## Summary

The gate is carefully built. The order of checks matches D2, the combined message matches prompt.md character for character, the prompt and tool text equal prompt.md exactly, and the schema is unchanged. Nothing raised on any odd `answer`, `caveats` or `evidence_query_ids` value I tried, and all 680 Unicode digit characters went through without an exception. The model-retry merge is clean, and the 526 tests pass. The weak spots are in the figure rules. Where the harness's own 2-decimal preview meets A2's 5% condition, honest answers are rejected (M-1). Some common business spellings either escape the check or are falsely rejected (m-2). One rule silently skips thousands-separated amounts from 1,900 to 2,100 (m-1).

## Findings

| # | Severity | Category | File | Line | Finding | Suggestion |
|---|----------|----------|------|------|---------|------------|
| M-1 | Major | Correctness (false rejection) | harness/answer_figures.py; harness/tools.py | 154-163; 78 | **A value the harness showed the model, copied verbatim, is rejected.** `_preview` rounds float cells to 2 decimals. For a cell below about 0.1, the shown value is more than 5% from the cell, so A2 blocks the rounding rule. Ran it: cell 0.012 is shown as 0.01, and `0.01` and `1%` are both rejected. Cell 0.0149: same. Cell 0.0351 is shown as 0.04, and `0.04` and `4%` are rejected. Cell 0.004 is shown as 0.0, and `0.0` and `0%` are rejected. Cells 0.071 and 0.0895 pass. Small shares and rates (refund rate, a channel's share) are ordinary DOUBLE results. The model cannot see more digits unless it re-queries, so a run can use up its submit budget. Spec §7a #7 says the preview rounding is covered by the rules, which holds only for 0.0895-sized cells. No golden case has a float cell below 0.05. | Also back a figure that equals the cell as the preview showed it: compare `goal` with `round(size, 2)` (and with its ×100 form for a percentage) before the 5% condition. Add a golden accept case: a cell of 0.012 written as `0.01` and as `1%`. |
| m-1 | Minor | Correctness (false acceptance) | harness/answer_figures.py | 119-124 | **Amounts from 1,900 to 2,100 written with a thousands separator are skipped as years.** Ran it: `revenue 2,000-3,000` against an unrelated cell names only `3,000`, and `2,050 orders` is never checked. No year is written with a comma. | Apply the year rule only when `match["whole"]` has no `,`. |
| m-2 | Minor | Correctness (both ways) | harness/answer_figures.py | 18-22, 93-97 | **Common magnitude and currency spellings are mishandled.** Never checked, because a letter touches the match (false acceptance): `$1.2B`, `$1.2b`, `$412mn`, `US$5,000`, `EUR5,000`, `5,000EUR`. Read as the bare number and falsely rejected against a cell of 1,200,000: `1.2 M`, `1.2 mn`, `$1.2 M`. Not read as a figure at all: `2 bn` and `4 M` (plain numbers up to 100). R-001 lists only `k`/`m`/`bn` written directly after the digits, so this follows the letter of the spec. But `B` and `mn` are standard in finance writing, and a model writing `$1.2B` gets that figure through unchecked. | Add `b`/`mn` (and a spaced `M`/`B`/`bn`) to the magnitudes. Treat `US$`, `A$`, `C$` and ISO codes beside the digits as a currency lead rather than "touching a name". Add both directions as unit cases. |
| m-3 | Minor | Performance (R-006, SC-003) | harness/answer_figures.py | 79-85 | **Not linear in two ways.** (1) `figure.text not in unbacked` is a list lookup, so the de-duplication is quadratic in the number of distinct unbacked figures. Ran it: 50k characters of distinct figures took 0.19 s, and 500k characters (71,428 figures) took 15.6 s. (2) Every figure is tried against every cell. Ran it: 200 unbacked figures against a cited 10,000 × 3 result took 2.1 s, and 50 took 0.5 s. The provider's max_tokens bounds both, so this is not a hang in practice, but R-006 says "linear". Every other adversarial input (long digit runs, comma groups, unclosed backticks, `-$` runs) was linear, at 0.03-0.63 s for 500k characters. | Keep a `seen` set beside the ordered list. Sort `sizes` once and use `bisect` to try only the cells within 5% of each target. |
| m-4 | Minor | Prompt/gate mismatch | harness/loop.py; harness/answer_figures.py | 27, 189-197; 35 | **The model is told "You may round it" and "rounding is fine", but A2 rejects honest rounding of small figures.** Ran it: `about 1%` for 0.012, `about 2%` for 1.8 and `about 3%` for 0.0325 are all rejected. The README and the design state A2, so this is a documented limit of the gate. It is not documented in what the model sees, so it will show up as text rejections in TC-M01. Prompt changes are a hard stop, so this is the user's call. | Either relax A2 for figures with one significant digit (for example, a half-place absolute bound), or have the user approve a prompt line saying that rounding must stay within 5%. |
| m-5 | Minor | Correctness (false rejection) | harness/answer_figures.py | 17-24 | **Other number forms outside R-001 misread.** Ran each one: `399 970`, `399 970` and `399 970` (space, no-break space and thin space as separators) are read as two figures, 399 and 970, and both are rejected. `1.234,5` (European) is read as 1.234. `1,23,456` (Indian) is read as 23,456. `.5 million` is read as **5,000,000**, a wrong value that is either a false rejection or a match on the wrong cell. `12.4％` (fullwidth) and `12.4٪` (Arabic) are not read as percentages, so `12.4` is checked alone. Of these, only the `.5` misread is clearly a defect. The rest are forms R-001 does not claim. | Allow `(?<!\d)\.\d+` as a whole-less decimal. Optionally accept no-break and thin space as thousands separators. List the rest in the README as not read. |
| n-1 | Note | Spec drift | .sdlc/explanation-check/feature-spec.md | R-006 | R-006 says an `answer` or caveat that is not text is "checked in its text form". D2 and the code reject it with "answer must be text and caveats must be a list of text." The code follows the later design, but the spec was never amended. | Amend R-006 to match D2. |
| n-2 | Note | Robustness (pre-existing) | harness/loop.py | 177 | `float(answer["headline_value"])` raises OverflowError for an int headline beyond the float range. Ran it: `headline_value: 10**400`, which `json.loads` produces from a 401-digit literal, raised out of `_submit`. This was already true on main. I-7 is scoped to the text check, so it is not introduced here. The same `float()` in `checks.numbers_in` raises on `Decimal('sNaN')` or ints beyond 1e308, but DuckDB cannot return those: HUGEINT fits, and VARINT/BIGNUM come back as `str`. | Treat a non-finite or overflowing headline as "must be a number" in `_headline_problem`. |
| n-3 | Note | SC-001 scope (pre-existing) | harness/loop.py | 163 | The "Cite query ids" sentence echoes unknown ids in full and without a length limit. Ran it: a 1,000-character id was echoed whole. This was already on main, and the feature's own echo stays at most 5 × 24 characters. Separately, `\s?` before a magnitude or `percent` lets control whitespace such as `\x1f` or ` ` into echoed figure text. compare's `clean` covers the terminal. | Optionally cut each echoed unknown id to 24 characters, as the figures are. |
| n-4 | Note | Docs | harness/loop.py | 1-6 | The module docstring still says an answer counts "once its headline number is found", which is incomplete now that the figures are checked too. | Add "and every figure in its text". |
| n-5 | Note | Code quality | harness/loop.py | 166-177 | `_cited_results` is built twice per submit, once in `_unbacked_figures` and once in `_evidence_problem`. This is harmless. | Pass the list once. |
| n-6 | Note | Test style | tests/test_eval_scorecard.py | 264-269 | Imports in the middle of the file carry `# noqa: E402`. | Move them to the top. |
| n-7 | Note | Hygiene | .sdlc/explanation-check/progress.yaml | — | The worktree has an uncommitted change (an arbiter log entry for the verify gate). | Commit it with the next fix round or drop it. |

Each finding above was run, either through `unbacked_figures`/`figures_in` directly or through `AgentRun._submit` with a fake toolbox and trace.

## Documented limits confirmed (not defects)

These follow R-002, C3, §5 or §9 as written:

- The sign is ignored: `-5,000` is backed by a cell of 5000.
- `36%` is backed by a count of 36 (C3).
- `400k` is backed by any cell from 380,000 to 420,000, and `100%` by 0.9524 (A2 at its edge, by design).
- Text inside backticks is never checked. A model can hide a figure there (R-002 e).
- Thresholds restated from the question (`orders over 500`), row counts (`10,000 rows`), `top 150` and ids like `order 10432` are rejected (§5 deferred, Q3).
- `400km`, `5GB` and `1990s` are skipped because a letter touches them (R-002 d).
- Version strings, IP addresses and phone numbers are checked as figures.
- Numbers written as words are not read.

## Checked and fine

- The order of checks in `_submit` is argument names, headline type, text type, citations, then headline evidence and figures in one rejection (D2). `text_rejections` is incremented only when figures failed, and combined rejections count once (D3). The submit budget and the "rejected N times" failure are unchanged.
- Amendment A3 holds: `None`, `"q1"`, `7`, a dict, `[["q1"]]`, `[None]` and `[1]` as ids all give the "none cited" rejection. `answer`/`caveats` of `None`, a number, a list, a dict, bytes, a tuple, a nested list or `["ok", None]` all give the not-text rejection. A NaN or inf headline gives today's sentence. No exception in any of these.
- SC-001 for this feature: only figure text is echoed, at most 5 figures, each cut to 24 characters, then `and N more`. GD-032's injection text is not echoed.
- `SYSTEM_PROMPT` equals the prompt.md block exactly. So do the `submit_answer` description and the `answer` and `evidence_query_ids` descriptions. Without descriptions, all five tool schemas equal main's, and the other four tools are byte-identical to main's.
- Both rejection messages in prompt.md are produced exactly, which I reproduced as well as tested.
- Cells: bool, None, text, NaN, inf and `Decimal('NaN')`/`Decimal('Infinity')` back nothing, a `Decimal` cell works (GD-009), and 2**127 works. Zero against zero works. Extreme figures do not raise: 400-digit figures, 500-place decimals, `9…9bn`, 1.797e308 written out. All 680 Unicode `\d` characters in four layouts, lone surrogates and NUL runs do not raise either.
- Scorecards: `setup.answer_checks`, the `text_rejections` row field (default 0, after `trace` and before `model_retries`, as the model-retry merge note requires), `graded_on` and `schema_version` are unchanged. `compare` reads a missing `answer_checks` as `headline_value`, shows the notice in both directions, and cleans hand-edited values. A different `graded_on` is still refused.
- Tests: the golden tests read `golden-data.json` directly, so they are the real 24 cases, and they assert the exact unbacked list. No line from main's tests was removed or weakened. The only changed line is `ROW_FIELDS`, extended. The renamed test is new on this branch and still pins the full field order.
- Code limits: every function in the changed files is at most 40 lines, has cyclomatic complexity at most 10, nesting at most 3 and at most 4 parameters. Files: `loop.py` 227 lines, `answer_figures.py` 163. Comments explain why. No exception is swallowed. No new dependency.
- The README paragraph matches the code: what is read, the 0.5% and 5% rules, sign, percent ÷100, the skip list, the budget, and what a pass does and does not mean. It does not mention m-1, m-2 or M-1.

## Coverage Assessment

### Requirements Coverage

| Requirement | Covered by Tests | Covered by Code | Gap |
|---|:-:|:-:|---|
| R-001 | Yes | Partly | m-2, m-5 (`B`, `mn`, spaced magnitudes, `.5`) |
| R-002 | Yes | Yes | m-1: thousands-separated 1,900–2,100 skipped as years |
| R-003 | Yes | Partly | M-1: preview-rounded small cells; m-4 |
| R-004 | Yes | Yes | — |
| R-005 | Yes (golden 15/15) | Yes | Golden data has no small float cell (M-1) |
| R-006 | Yes | Yes | m-3: not linear on many distinct figures or large results; n-1 spec drift |
| R-007 | Yes | Yes | — |
| R-008 | Yes | Yes | — |
| R-009 | Yes | Yes | — |
| R-010 | Yes (offline) | Yes | TC-M01 real-model run outstanding |

### Test Plan Coverage

TC-001 to TC-026 each have a test, and all pass (526 in total). TC-M01 is manual and has not been run.

## Verdict Rationale

One major finding: M-1 is a false rejection on a common, honest path (copying the preview value of a small share), and that is the feature's stated main risk. So: Request Changes. No critical finding. No security-floor item applies: no injection, no secrets, no new tool or agency.

## Hand-off to PR Plan

| Suggested PR | Rationale | Files | Related Tasks | Notes |
|---|---|---|---|---|
| One PR | One concept: the gate and its records | harness/answer_figures.py, loop.py, tools.py, scorecard.py, evals.py, compare.py, README.md, tests, .sdlc/explanation-check | T-001 to T-004 | Merge after the user's TC-M01 run, or after the user accepts that gap |

## Resolution (fix round, 2026-12-07; user: "Yes, start fixes"; arbiter: edge)

| Finding | Status |
|---|---|
| M-1 | Fixed (amendment A4): a figure equal to a cell as run_sql showed it passes. Golden cases GD-013, GD-014. |
| m-1 | Fixed (A5): the year rule needs no thousands separator. |
| m-2 | Fixed in part (A6): `B`, `mn`, `US$`, `EUR` are read. Not done, by the approved scope: a spaced magnitude letter (`1.2 M`, `2 bn`). |
| m-3 | Fixed in part: duplicates through a set, cells collected once (500k characters: 15.6 s → 0.4 s). Not done: every figure is still tried against every cell, so many unbacked figures against a very large result are not linear, as R-006 says. |
| m-4 | Fixed (A7): rule 6 and the rejection say "within 5%". |
| m-5 | Fixed in part (A6): `.5 million`, no-break and thin spaces. Not supported and listed in the README: European and Indian formats, a plain space. Not listed anywhere: fullwidth and Arabic percent signs. |
| n-1, n-4, n-5 | Fixed. |
| n-2, n-3 | Left: already on main. |
| n-6, n-7 | Left (test import style); progress.yaml committed. |

Open for the user after the fix round: (1) bare, case-insensitive `b` and `mn` now read "step 3b" as 3 billion and "5mn" as 5 million; (2) `answer_figures.py` imports the private `_preview` from `tools.py`; (3) the residues marked "Not done" above. The fixes were not re-read by the reviewing model; they are covered by tests and the arbiter's read.
