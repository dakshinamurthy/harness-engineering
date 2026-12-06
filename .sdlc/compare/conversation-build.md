# Compare command - build conversation

## 2026-12-07 — T-001 built (sandbox, headless)
- Seams: `compare(read_scorecard(old), read_scorecard(new))` for the numbers (misses layout); `render` for the text; `main()` with `sys.argv` patched for dispatch, exit code and no file written.
- Red: 11 new tests failed against a skeleton (`KeyError: 'questions'`, argparse "invalid choice: 'compare'"). Green: 11 passed; whole suite 136 passed.
- Files: `harness/compare.py` (new, 132 lines), `harness/__main__.py` (compare sub-command, dispatched before `load_config`), `tests/test_compare.py` (new). No existing test line changed.
- Followed tasks.md where the build brief differed: `check_comparable` exists as an accepting stub and `main()` already catches `CompareError` (exit 2); both get their tests in T-002.
- Left for T-002: `read_scorecard` does no checks, so a missing or malformed file is still a traceback; a scorecard with a zero `total` would divide by zero. Left for T-003: notices, failure reasons, string cleaning, docstring, README.
- Choices: `read_scorecard` returns the file's dict plus `file` (the path as typed, P-7); a zero change or difference prints without a sign (`0.0`); one extra test pins P-5 (2/3 → 1/3 is -33.3).
- tasks.md status and ticks were not edited (the sandbox may only append here).

## 2026-12-07 — T-002 built (sandbox, headless)
- Seams: `read_scorecard(path)` for each file refusal; `check_comparable(old, new)` for each pair refusal; `main()` with `sys.argv` patched for exit 2, one stderr line, empty stdout, no file written.
- Red: 32 new tests failed against T-001's module (`DID NOT RAISE CompareError`, `assert 0 == 2`, raw `FileNotFoundError`/`JSONDecodeError`/`KeyError`); 4 of them first failed on a test set-up slip (file already existed), were fixed and seen red again against the old module. Green: whole suite 169 passed.
- Files: `harness/compare.py` (236 lines), `tests/test_compare.py`. One existing test line changed: the `from harness.compare import` line gained `CompareError`; `import json` added. No assertion changed.
- Choices: missing fields are named by dotted path (`setup.graded_on`, `summary.per_question.<id>`, `runs[0].expected`); a zero `total` is `has no runs ('<name>.total' is 0)`; `[]` is `is not a scorecard (not a JSON object)`; a folder or unreadable file is `is not a scorecard (cannot be read)`; non-UTF-8 bytes count as not valid JSON; an empty "only in" side is left out of the different-questions line.
- Caught exceptions: `FileNotFoundError`, `OSError`, `UnicodeDecodeError`, `json.JSONDecodeError` only.
- Left open: value types are not checked (a `total` that is text, or a question id that is a list, would still be a traceback); `compare.py` has 64 lines left for T-003 under the 300 limit; file strings in messages are not cleaned until T-003.
- tasks.md status and ticks were not edited (the sandbox may only append here).
