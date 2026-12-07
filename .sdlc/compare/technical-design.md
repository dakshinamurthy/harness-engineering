# Compare command — technical design

Status: Ready for approval · Spec: [feature-spec.md](feature-spec.md) · Date: 2026-12-07

## TL;DR

`harness compare <old> <new>` reads two scorecard files and prints what changed. One new module, `harness/compare.py`, reads, checks, compares and renders as four separate steps. `main()` runs `compare` before it loads the config, so the command needs no config file, profile or key. The scorecard format is unchanged. No new dependency; about 150 lines of code and 20 tests.

## MVP scope

In: R-001 to R-009. Out: a gating flag or non-zero exit on a worse result (Q-A), machine-readable output (Q-B), "latest two" selection, more than two scorecards, any change to how evals run or are recorded.

## Decision log

Every decision was ruled **inside** by the arbiter (sonnet) on 2026-12-07; none needed the user.

| # | Decision | Why |
|---|---|---|
| D1 | New module `harness/compare.py` with `CompareError(ValueError)`, `read_scorecard(path)`, `check_comparable(old, new)`, `compare(old, new)` returning plain data, and `render(comparison)`. | One concept per module. Reading and comparing are separate from rendering so tests assert on numbers, not column spacing. |
| D2 | `main()` dispatches `compare` before `load_config`. `CompareError` is caught there and printed as `harness: error: <message>` on stderr, exit code 2. Global `--config`, `--model` and `--model-id` are ignored for `compare`. | R-006: today `load_config` runs first (`harness/__main__.py:54`), so a missing key variable would stop `compare`. |
| D3 | Figures come from each scorecard's own `summary`. `runs` is read only for per-question failure reasons and each question's `expected`. `harness/scorecard.py` is not changed. | Spec Q13; `schema_version` stays 1 (contract I-4). |
| D4 | Every string taken from a scorecard file is cleaned before printing: non-printable characters become `?`, and a failure reason is cut to 120 characters. Reasons are matched by exact text before the cut. | SC-001: failure reasons can hold model-server text. The arbiter widened this from failure reasons to every string from a file. |
| D5 | Tests build scorecards with the real writer (`scorecard.claim`, `finish`, `RunRow`) under pytest's `tmp_path`, passing a hand-built setup dict. Refusal cases edit those files by hand. | A future format change then breaks the compare tests. `setup_record` is avoided because it runs git. |
| D6 | Output is a fixed-width plain-text table built with `str` formatting. README gains a "Compare two scorecards" section. | Q-B; no new dependency. |

## How it works

```mermaid
flowchart LR
    A["harness compare old.json new.json"] --> B[main: dispatch before load_config]
    B --> C[read_scorecard x2]
    C --> D[check_comparable]
    D --> E[compare → plain data]
    E --> F[render → text on stdout, exit 0]
    C -- "missing, not JSON, fields missing, not complete, schema ≠ 1" --> X["CompareError → 'harness: error: …', exit 2"]
    D -- "different questions, graded_on or expected" --> X
```

*Caption: four steps; any refusal prints one line and no comparison.*

### Output shape

```
Comparing
  old: 20261206-2154-gemini-gemini-4-hydrogen.json   gemini / gemini-4-hydrogen   3 runs per question
  new: 20261207-1010-gemini-gemini-4-hydrogen.json   gemini / gemini-4-hydrogen   3 runs per question
Notices
  code commit differs: fba7756 → d8fbe1e
  old was run with uncommitted changes (dirty)

question               passed old  new  change   steps old  new  diff   in-tokens old   new    diff   out-tokens …   seconds …
emea-march                    3/3  2/3  -33.3 pt       4.0  5.3  +1.3        8,655   9,120   +465   …
…
overall                     13/15 12/15  -6.7 pt       …

Failure reasons                                              old  new
  overall     wrong number                                     2    2
              Answer rejected 3 times. Last reason: …          0    1
  emea-march  Answer rejected 3 times. Last reason: …          0    1

3 runs per question on each side. Differences this small can come from run-to-run variation alone.
```

Rules: a null average prints `n/a` for the value and its difference (R-004). No word that judges a difference appears (R-003). A profile or model difference is shown in the header lines; limits, repeat, commit, `dirty` and an unknown commit appear under Notices (R-007). The last line is fixed text with the run counts filled in.

### Refusal messages

Each names the file (by name, not contents) and the reason:

- `<file>: not found` / `is not a scorecard (not valid JSON)` / `is missing '<field>'`
- `<file>: is not complete (status: incomplete); an eval that stopped early cannot be compared`
- `<file>: schema_version <n> is not supported (this version reads 1)`
- `the two scorecards cover different questions: only in old: …; only in new: …`
- `the two scorecards were graded differently (graded_on: … vs …)`
- `question '<id>' has a different expected value in each scorecard (… vs …)`

## Changes by layer

| File | Change |
|---|---|
| `harness/compare.py` (new, about 150 lines) | The five names in D1, plus small helpers for the setup notices, the per-question reason counts and number formatting. |
| `harness/__main__.py` | `compare` sub-command with `old` and `new` path arguments. `main()` handles it before `load_config`, catching `CompareError`. Module docstring updated. |
| `README.md` | "Compare two scorecards" section: the command, what it shows, what it refuses, and that it claims nothing about significance. |
| `tests/test_compare.py` (new) | See Testing. |

`harness/scorecard.py`, `harness/evals.py` and `harness/config.py` are not changed. All files stay under the code limits; `render` is split into one helper per block so no function passes 40 lines.

## Security, reliability, performance

- **No secrets involved**: the command reads two files the user names and prints. It reads no environment variable, config, key or network (R-006).
- **Untrusted text**: strings from a scorecard are cleaned before printing (D4). A malformed file gives one line, never its contents (SC-002).
- **Stated limit**: scorecards do not record the grading tolerance or the question wording, so a change to either under the same ids is not detected. The commit notice is the hint.
- **Performance**: two small JSON files; nothing to tune.

## Testing

| Test | Covers |
|---|---|
| Two scorecards built with the real writer: per-question and overall `k/N`, percentage-point change, averages and differences in the data returned by `compare` | R-002 |
| The same file twice shows no change | R-001, Q14 |
| A side with null token averages gives `n/a` in the rendered text | R-004 |
| Rendered text holds none of a fixed list of verdict words and ends with the caution line | R-003 |
| Each refusal in R-005, one case each: message names the file and reason, no comparison printed | R-005 |
| Different profile or model shown in the header; different limits, repeat, commit, `dirty`, unknown commit each give a notice | R-007 |
| A question failing for different reasons on each side lists both with a count per side; exact-text match | R-008 |
| A failure reason with control characters and 500 characters is cleaned and cut | D4 |
| `main()` with `compare` and no config file, and with a `gemini`-style profile whose key variable is unset: comparison printed, exit 0 | R-006, D2 |
| `main()` with a refused pair: one line on stderr, exit 2 | R-005, D2 |
| `init-data`, `ask` and `eval` still load the config first (existing tests stay green) | I-4 |

All offline; no scorecard fixture is committed; `evals/results/` is never read.

## Rollout

Local tool; no migration. The command works on any `schema_version` 1 scorecard already written.

## Source control

| Repo | Branch | Base | Created at |
|---|---|---|---|
| data-agent-harness | feature/compare | main | 2026-12-07 |

## Stacks in scope

backend (Python, pytest).

## Amendment approved in the build phase (2026-12-07, user: "Yes, approve split")

- **A1, amends D1**: the feature is two modules, not one. `harness/compare.py` reads, checks and compares (and holds `clean`, since refusal messages need it); `harness/compare_text.py` renders. Why: one file would have passed the 300-line limit, and the split follows D1's own reason for keeping rendering separate. The orchestrator made this split before asking; the arbiter ruled it outside and the user then approved it.

## Amendments approved in the review phase (2026-12-07, user: "Agree")

- **A2, amends plan decision P-3**: numeric `expected` values are compared with `math.isclose(rel_tol=1e-9)`; anything that is not a number keeps exact equality. Why: `expected` is stored unrounded (e.g. `399970.5600000001`), so exact equality refuses fair pairs (review finding 1).
- **A3, amends D3**: `runs` is also read to count, per question and overall, how many runs reported token usage. The count is shown beside a token average only when it is fewer than that side's runs, e.g. `100 (1/3)`. Why: a token average covers only runs that reported usage, and the summary does not record how many (review finding 3).
- **Left as is, by the user's decision**: a summary that disagrees with its own runs is printed without a notice. The harness writes both together, and D3 treats the summary as the scorecard's own statement.

## Amendment approved before the merge (2026-12-07, user: "Yes")

- **A4, amends D1 and A1**: three modules. `harness/compare_read.py` loads one scorecard file, refuses what is not a usable scorecard, and holds `clean`, `CompareError` and the shared constants; `harness/compare.py` checks the pair and compares (and re-exports the names callers used before); `harness/compare_text.py` renders. Why: `compare.py` had reached 299 of 300 lines and one function had been tightened to fit; after the move it is 146 lines and `_expected` is a plain loop again.
- **Left as is, by the user's decision**: `-0.0` in a file prints as `-0.0`; `true` and `1` count as the same expected value; a huge finite count prints as given. None can occur in a scorecard the harness writes.
