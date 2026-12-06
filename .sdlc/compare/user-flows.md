# Compare command - User Flows

Date: 2026-12-07 · Inputs: [feature-spec.md](feature-spec.md) (R-001 to R-009, Q-A, Q-B), [technical-design.md](technical-design.md) (D1–D6)

## TL;DR

- **Primary flow**: run two evals, then `harness compare <old> <new>`; read the header, notices, table, failure reasons and the caution line. Exit 0.
- **6 flows**: 1 primary, 2 error, 3 edge. All are one command and what it prints: no screen, browser, server, model or file written.
- **Security review was skipped.** The spec's callouts stand in for its abuse flows: SC-001 and SC-002 → UF-006.
- **Seven plan decisions** (P-1 to P-7) fill gaps between spec, design and code. None changes an approved requirement or decision.

One actor: the user at a terminal.

## Plan decisions that shape the flows

| # | Decision | Why |
|---|---|---|
| P-1 | The header lines show each side's profile name and model (design). Every profile field that differs (the spec's eight) is also one notice line, `profile <field>: old → new`. With no setup difference the Notices block is the one line `setups match`. | R-007 asks for all eight fields and a "nothing differs" line; the design's output shape shows neither. This keeps the design's shape and meets the spec. |
| P-2 | `read_scorecard` checks in this order: file can be read → is a JSON object → `schema_version` is 1 → `status` is `complete` → the remaining fields are present. | A claimed scorecard has no `runs` or `summary` (`harness/scorecard.py:123`), so a fields-first check would say "is missing 'runs'" instead of "is not complete". |
| P-3 | `expected` is compared with exact equality, using each question's first row on each side. | The spec left "exact or near-exact" to the design; the design is silent. Both values come from the same query on the same warehouse and the message shows both. |
| P-4 | "Reads no environment variable" is proven below `main()`: `read_scorecard` → `check_comparable` → `compare` → `render` run with `os.environ.get` and `os.getenv` raising, and `harness/compare.py` names neither `os`, `subprocess` nor `load_config`. Through `main()` the test makes `load_config` and `subprocess.run` raise. | Checked on this machine (Python 3.12): `argparse` itself calls `os.environ.get` (through `gettext`) while parsing, for every command. The spec's given, taken literally, fails before `compare` starts. |
| P-5 | The pass-rate change is worked out from `passed` and `total`, one decimal, as `-33.3 pt`. Steps and seconds print with one decimal; token averages as whole numbers with thousands separators (`8,655`), as the design shows. | `pass_rate` is stored rounded to 3 places, so 1/3 against 2/3 would print -33.4. The spec's R-004 example wrote `1200.0`; the design's shape wins. |
| P-6 | When the two repeats differ, the last line names both: `3 runs per question in old, 2 in new. Differences this small …`. | R-003 asks for both counts; the design's fixed line covers only equal counts. |
| P-7 | Files are named as the user typed the paths. A folder, an unreadable file, bytes that are not UTF-8 and JSON that is not an object all read `<file>: is not a scorecard (…)`. A field of the wrong type is reported as missing. | The design lists three read errors; these are the rest of R-005 (a) and SC-002, in the same one-line form. |

## Flow Index

| ID | Flow | Type | Requirements / decisions |
|----|------|------|--------------------------|
| UF-001 | Compare two comparable scorecards | Primary | R-001, R-002, R-003, R-004, R-008, D1, D3, D6 |
| UF-002 | One file is not a usable scorecard | Error | R-005 a–c, D2, P-2, P-7 |
| UF-003 | The two scorecards cannot be compared fairly | Error | R-005 d–f, D2, P-3 |
| UF-004 | The setups differ | Edge | R-007, P-1, P-6 |
| UF-005 | No config file, profile or key | Edge | R-006, D2, P-4 |
| UF-006 | A scorecard holds hostile or broken text | Edge | R-008, D4, SC-001, SC-002 |

---

## UF-001: Compare two comparable scorecards

**Trigger:** `harness compare <old> <new>`. **Preconditions:** two `complete`, `schema_version` 1 scorecards over the same questions.

| # | Actor | Action | System response |
|---|-------|--------|-----------------|
| 1 | User | Runs the command | `main()` sees `compare` and never calls `load_config` |
| 2 | System | Reads and checks both files | Nothing printed yet |
| 3 | System | Prints header, Notices, the table (questions in old's order, then `overall`), failure reasons, the caution line | `k/N` on both sides with the change in points; old, new and difference for steps, tokens, seconds; `n/a` where a token average is null |
| 4 | User | Reads the result | Exit 0 whatever the numbers show (Q-A); no file created or changed |

```mermaid
flowchart TD
    A["harness compare old new"] --> B[read both files]
    B -- "unreadable, schema ≠ 1, not complete, field missing" --> X["one 'harness: error: …' line on stderr, exit 2, stdout empty"]
    B --> C[check the pair]
    C -- "different questions, graded_on or expected" --> X
    C --> D[header + notices + table + failure reasons + caution line, exit 0]
```

**Success exit:** comparison on stdout, exit 0. The same file twice is allowed and shows no change. **Failure exits:** UF-002, UF-003.

## UF-002: One file is not a usable scorecard

**Trigger:** either path is missing, a folder, not JSON, a scorecard of another `schema_version`, one whose eval did not finish, or one lacking a field.

| Case (checked in this order, old first) | Message after `harness: error: ` |
|---|---|
| Missing | `<file>: not found` |
| Not JSON, not an object, unreadable | `<file>: is not a scorecard (…)` |
| Other version | `<file>: schema_version <n> is not supported (this version reads 1)` |
| Not finished | `<file>: is not complete (status: incomplete); an eval that stopped early cannot be compared` |
| Field missing | `<file>: is missing '<field>'` |

**Failure exit:** one line on stderr, exit 2, stdout empty, no traceback, nothing from the file's contents (SC-002).

## UF-003: The two scorecards cannot be compared fairly

| Case | Message |
|---|---|
| Different question sets (order ignored) | `the two scorecards cover different questions: only in old: …; only in new: …` |
| Different `graded_on` | `the two scorecards were graded differently (graded_on: … vs …)` |
| A question's `expected` differs | `question '<id>' has a different expected value in each scorecard (… vs …)` |

**Failure exit:** as UF-002. A limit stays: a changed tolerance or question wording is not recorded and so not caught (spec §9).

## UF-004: The setups differ

The comparison is still printed and the exit code is still 0. Under Notices, one line each: a differing profile field (P-1), a differing `limits` value (name and both values), a different `repeat`, a different `code.commit`, `dirty` true on a side (names the side), an unknown commit on a side. With different repeats the `k/N` pairs have different N and the last line names both counts (P-6).

## UF-005: No config file, profile or key

`harness compare old new` succeeds in a folder with no `harness.toml`, with a default profile whose key variable is unset, and with `--config`, `--model` or `--model-id` naming things that do not exist (accepted and ignored). `init-data`, `ask` and `eval` still load the config first and behave as today (I-4).

## UF-006: A scorecard holds hostile or broken text

Every string taken from a file (profile and model names, question ids, failure reasons, and the values quoted in a refusal) has non-printable characters replaced by `?` before printing; a failure reason is cut to 120 characters after it has been counted by its full text. A wrong file named by mistake (for example a `.env`) gives one line that names the path and the reason, never its contents.
