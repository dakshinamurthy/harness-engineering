# Compare command - build conversation

## 2026-12-07 — T-001 built (sandbox, headless)
- Seams: `compare(read_scorecard(old), read_scorecard(new))` for the numbers (misses layout); `render` for the text; `main()` with `sys.argv` patched for dispatch, exit code and no file written.
- Red: 11 new tests failed against a skeleton (`KeyError: 'questions'`, argparse "invalid choice: 'compare'"). Green: 11 passed; whole suite 136 passed.
- Files: `harness/compare.py` (new, 132 lines), `harness/__main__.py` (compare sub-command, dispatched before `load_config`), `tests/test_compare.py` (new). No existing test line changed.
- Followed tasks.md where the build brief differed: `check_comparable` exists as an accepting stub and `main()` already catches `CompareError` (exit 2); both get their tests in T-002.
- Left for T-002: `read_scorecard` does no checks, so a missing or malformed file is still a traceback; a scorecard with a zero `total` would divide by zero. Left for T-003: notices, failure reasons, string cleaning, docstring, README.
- Choices: `read_scorecard` returns the file's dict plus `file` (the path as typed, P-7); a zero change or difference prints without a sign (`0.0`); one extra test pins P-5 (2/3 → 1/3 is -33.3).
- tasks.md status and ticks were not edited (the sandbox may only append here).
