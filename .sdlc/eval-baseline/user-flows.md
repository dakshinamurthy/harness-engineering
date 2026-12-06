# Eval baseline - User Flows

Date: 2026-12-06 · Inputs: [feature-spec.md](feature-spec.md), [technical-design.md](technical-design.md) (D1–D10)

## TL;DR

- **Primary flow**: `harness eval --repeat N` runs every golden question N times and writes one scorecard JSON to `evals/results/`.
- **7 flows**: 1 primary, 1 alternative, 3 error, 2 edge (one of them the abuse flow for file names and secrets).
- **This is a local command-line tool.** There is no screen, browser or server, so every flow is a command and what it prints or writes. No UI designs exist or are needed.
- **Security review was skipped** (exposure `personal`). The spec's callouts SC-001 to SC-004 stand in for its abuse flows; they are mapped in UF-006.
- **Three plan decisions** fill gaps the design left open (P-1 to P-3 below). Nothing is still open in the flows themselves.

One actor throughout: the user at a terminal. Branch points are shown in each diagram, so there is no separate decision table.

## Plan decisions that shape the flows

| # | Decision | Why |
|---|---|---|
| P-1 | An eval that selects no question (unknown `--only` id) stops with an error before the scorecard is claimed. No file is written. | The design is silent. An empty scorecard has no pass rate (0/0) and would sit beside real ones. |
| P-2 | The expected value of every selected question is computed **before** the claim, not inside the loop as the design's diagram shows. | A missing warehouse or a broken `expected_sql` then leaves no claimed file behind and costs no model call. Still once per question. |
| P-3 | Before the first run the eval prints one line: number of runs (questions × repeats), profile and model. | SC-003: the spec left this to design and the design did not decide. No upper bound on `--repeat` (open question for the user). |

## Flow Index

| ID | Flow | Type | Requirements |
|----|------|------|-------------|
| UF-001 | Run the eval with repeats and get a scorecard | Primary | R-001, R-002, R-003, R-004, R-005, R-009, R-010, R-011, R-012 |
| UF-002 | Run one question, or with the default repeat | Alternative | R-002, R-004 |
| UF-003 | Invalid `--repeat` | Error | R-002 |
| UF-004 | Scorecard name already taken | Error | R-003 |
| UF-005 | Runs fail during the eval | Error | R-006, R-007, R-010, R-012 |
| UF-006 | Unsafe model id or secrets in the profile | Edge (abuse) | R-003, R-008, R-011 |
| UF-007 | The eval cannot start or does not finish | Edge | R-003, R-011 |

---

## UF-001: Run the eval with repeats and get a scorecard

**Type:** Primary · **Trigger:** `harness --model claude eval --repeat 3` · **Preconditions:** warehouse built (`harness init-data`); model reachable.

| # | Actor | Action | System response |
|---|-------|--------|-----------------|
| 1 | User | Runs the command | Parser accepts `--repeat 3`; config loads |
| 2 | System | Computes the expected value of each question (P-2) | — |
| 3 | System | Claims `evals/results/<YYYYmmdd-HHMM>-<profile>-<model>.json` | File exists with `status: "incomplete"` and the setup |
| 4 | System | Prints the planned run count (P-3), then runs each question 3 times | One PASS/FAIL line per run with its repeat number; one trace per run ending `-r<N>` |
| 5 | System | Finishes the scorecard | Rows and summary written, `status: "complete"`; path and overall count printed |
| 6 | User | Reads the summary, commits the scorecard | — |

```mermaid
flowchart TD
    A([harness eval --repeat 3]) --> B[Expected values, then claim file]
    B --> C[Run question q, repeat r]
    C --> D[Row: passed or failed + reason]
    D --> E{More runs?}
    E -- yes --> C
    E -- no --> F[Finish scorecard, print path]
    F --> G{Every run passed?}
    G -- yes --> H([Exit 0])
    G -- no --> I([Exit 1])
```

| Exit | Condition | Outcome |
|------|-----------|---------|
| Success | Every run passed | Complete scorecard, exit 0 |
| Failure | At least one run failed | Complete scorecard, exit 1 (R-010) |

## UF-002: Run one question, or with the default repeat

**Type:** Alternative · **Trigger:** `harness eval` or `harness eval --only emea-march` · **Preconditions:** as UF-001.

| # | Actor | Action | System response |
|---|-------|--------|-----------------|
| 1 | User | Omits `--repeat` and/or passes `--only <id>` | Repeat defaults to 1 |
| 2 | System | Runs as UF-001 over the selected questions | Scorecard `setup.question_ids` lists only what ran; `setup.repeat` is 1 |

```mermaid
flowchart TD
    A([harness eval --only ID]) --> B{ID matches a golden question?}
    B -- yes --> C[UF-001 over that question]
    C --> D([Scorecard lists that one id])
    B -- no --> E([Error naming the id, no file, non-zero exit])
```

| Exit | Condition | Outcome |
|------|-----------|---------|
| Success | Id found | Scorecard that cannot be mistaken for the full baseline (Q6) |
| Error | Id not found (P-1) | Error before the claim; no scorecard |

## UF-003: Invalid `--repeat`

**Type:** Error · **Trigger:** `harness eval --repeat 0` (or `-1`, or `abc`).

| # | Actor | Action | System response |
|---|-------|--------|-----------------|
| 1 | User | Passes a repeat below 1 | Parser prints an error naming `--repeat` and exits 2 |

```mermaid
flowchart TD
    A([harness eval --repeat 0]) --> B{Whole number of 1 or more?}
    B -- no --> C([Error names --repeat, exit 2, nothing loaded or run])
    B -- yes --> D([UF-001])
```

| Exit | Condition | Outcome |
|------|-----------|---------|
| Error | Value below 1 or not a number | No config load, no model call, no file (D4) |

## UF-004: Scorecard name already taken

**Type:** Error · **Trigger:** a second eval run for the same profile and model within the same minute, or a leftover file with that name.

| # | Actor | Action | System response |
|---|-------|--------|-----------------|
| 1 | User | Runs the eval | Claim (exclusive create) finds the file |
| 2 | System | Stops with an error naming the file | Existing file untouched; no run started |

```mermaid
flowchart TD
    A([harness eval]) --> B[Claim scorecard name]
    B --> C{File already exists?}
    C -- yes --> D([Error names the file, non-zero exit, no model call])
    C -- no --> E([UF-001 continues])
```

| Exit | Condition | Outcome |
|------|-----------|---------|
| Error | Name exists | Nothing overwritten, nothing paid for (D9). The user waits a minute or removes the stale file. |

## UF-005: Runs fail during the eval

**Type:** Error · **Trigger:** model unavailable, refusal, a used-up budget, or a wrong number in any run.

| # | Actor | Action | System response |
|---|-------|--------|-----------------|
| 1 | System | A run ends without the right number | Row: `passed: false`, `failure_reason` = the run's own reason, or `"wrong number"` |
| 2 | System | Carries on with the next run | The eval never stops for a failed run |
| 3 | System | Finishes the scorecard | Summary counts each failure reason; a run with no usage has null tokens and is left out of token averages |

```mermaid
flowchart TD
    A[Run ends] --> B{Answered with the right number?}
    B -- yes --> C[Row passed]
    B -- no --> D[Row failed with its reason]
    C --> E[Next run]
    D --> E
    E --> F([Scorecard complete, exit 1 if any row failed])
```

| Exit | Condition | Outcome |
|------|-----------|---------|
| Failure | Any failed run | Complete scorecard, exit 1; each repeat has its own trace file (R-012) |

## UF-006: Unsafe model id or secrets in the profile

**Type:** Edge (abuse; SC-001, SC-002) · **Trigger:** `--model-id ../x/y` or `qwen2.5:14b`; a profile with `api_key`, or a `base_url` holding `user:password@` or a query string.

| # | Actor | Action | System response |
|---|-------|--------|-----------------|
| 1 | User | Runs the eval with such a profile or model id | Every character outside `A-Za-z0-9.-` in the name parts becomes `-`; the resolved path must be inside `evals/results/` |
| 2 | System | Records the setup | Listed profile fields only: no `api_key`; `base_url` without credentials or query |
| 3 | System | Starts each run's trace | `run_start` logs the same cleaned profile (D10); also true for `harness ask` |

```mermaid
flowchart TD
    A([eval with odd model id or secret-bearing profile]) --> B[Sanitise name parts]
    B --> C{Resolved path inside evals/results?}
    C -- no --> D([Error, nothing written])
    C -- yes --> E[Setup and traces use the cleaned profile]
    E --> F([Scorecard holds no key, password or token])
```

| Exit | Condition | Outcome |
|------|-----------|---------|
| Success | Always, for any model id | File inside `evals/results/`, no secret in scorecard or trace |
| Error | Path would leave the folder | Eval stops before any run |

## UF-007: The eval cannot start or does not finish

**Type:** Edge · **Trigger:** missing warehouse; git not readable; Ctrl-C or an unexpected exception mid-eval.

| # | Actor | Action | System response |
|---|-------|--------|-----------------|
| 1 | System | Warehouse missing | The existing error appears before the claim (P-2); no file, no model call |
| 2 | System | Git missing or not a repository | `setup.code` is `{commit: null, dirty: null}`; the eval runs (D8) |
| 3 | User / System | Interrupt or a bug mid-eval | The exception is shown; the claimed file stays `status: "incomplete"` with no rows (Q7, accepted). Traces survive. |

```mermaid
flowchart TD
    A([harness eval]) --> B{Warehouse readable?}
    B -- no --> C([Existing error, no file])
    B -- yes --> D[Claim; code version or nulls]
    D --> E{Interrupted or crashed?}
    E -- no --> F([UF-001 completes])
    E -- yes --> G([File left marked incomplete, error shown])
```

| Exit | Condition | Outcome |
|------|-----------|---------|
| Error | No warehouse | Visible error, nothing written |
| Partial | Interrupted | `incomplete` file the user can delete; never mistaken for a result |

---

## UX check

Backend-only command-line feature. No UI flows, screens or Figma validation apply.

## Requirement Traceability

| Requirement | Flows | Coverage |
|-------------|-------|----------|
| R-001 run measurements | UF-001 | Full (shown as row fields) |
| R-002 `--repeat` | UF-001, UF-002, UF-003 | Full |
| R-003 scorecard file, safe name, no overwrite | UF-001, UF-004, UF-006, UF-007 | Full |
| R-004 row fields, question ids | UF-001, UF-002 | Full |
| R-005 summary | UF-001, UF-005 | Full |
| R-006 failures never stop the eval | UF-005 | Full |
| R-007 null tokens | UF-005 | Full |
| R-008 no secrets | UF-006 | Full |
| R-009 offline scorecard test | UF-001 (driven with scripted models) | Full |
| R-010 exit code | UF-001, UF-005 | Full |
| R-011 setup record | UF-001, UF-006, UF-007 | Full |
| R-012 unique trace names | UF-001, UF-005 | Full |

## Uncovered Requirements

None.
