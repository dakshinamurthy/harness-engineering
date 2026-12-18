# Security review: dashboard-tile

> Reviewed 2026-12-18, before any code. Inputs: `feature-spec.md` (approved 2026-12-17, amended 2026-12-18), `technical-design.md` (approved 2026-12-18, D-1 to D-25), `prototype/v4/index.html`, ADR 0002 to 0005, `docs/architecture.md`, and the code the design builds on. `.sdlc/config.yaml`: `exposure: personal`. No `prompt.md` or golden data: the feature is not AI-driven. The reviewer could not reach the user; points that need the user's word are listed under "For the user to decide".

## TL;DR

- Verdict **Approve**, with conditions for the plan and build phases. Nothing Critical or High. The design's base is sound: values reach SQL only as bound parameters, the file is opened read-only, no key is loaded, and data is kept out of the script.
- The finding that matters most, **F-1 (Medium)**: "every value passes through `html.escape`" covers only what Python writes. The page's script also writes text (the tooltip, the paste lines, "Copied", renumbered ranks). The prototype does this with `innerHTML` and builds a selector from a tile id (`prototype/v4/index.html:354-363`, `:387`, `:396`). If the build carries that over, the escaping is undone in the browser. The fix is a rule, not a redesign: the script writes with `textContent` only, and a test bans the HTML-writing calls.
- Findings: 0 Critical, 0 High, 1 Medium (F-1), 6 Low (F-2 to F-7), 4 Info (F-8 to F-11).
- Before the plan phase: the user rules on three points (a sixth tile state for a failed query, F-6; whether switched-off tiles stay inside the file, F-7; the exact command text in the header, F-6). Everything else is a constraint for the plan, build and code review.

```mermaid
flowchart LR
  subgraph User["Local user (trusted, but text is not markup)"]
    CLI["dashboard --as-of DATE, --config"]
    DT["dashboard.toml"]
    MT["metrics.toml"]
  end
  subgraph Harness["harness process (no model, no key, no network)"]
    LT["dashboard_tiles.load_tiles"]
    BD["dashboard.build_dashboard"]
    MQ["metric_query.run_metric"]
    RP["dashboard_page.render_page"]
  end
  subgraph Lake["data/lake (read-only)"]
    D[("as_of=DATE.duckdb")]
  end
  subgraph Out["dashboards/ (git-ignored)"]
    P["as_of=DATE.html"]
  end
  subgraph Browser["Browser, file:// (the user or anyone the page is sent to)"]
    V["page + inline script under CSP"]
  end
  CLI -->|"Pass: parse_as_of -> date (F-5)"| BD
  DT -->|"F-4 types, sizes, echo"| LT --> BD
  MT -->|"Pass: metrics.py closed shapes"| LT
  BD -->|"Pass: check_request, bound ? (F-4 order)"| MQ --> D
  D -->|"rows, slice values, error text (F-2, F-6)"| BD
  BD --> RP -->|"F-2 escape, F-3 CSP, F-5 write"| P
  P -->|"F-1 script sinks, F-6 and F-7 what a reader sees"| V
```

*Each box is a trust zone; each crossing names its finding or why it passes.*

## Verdict: Approve

## Executive Summary

The review covered a command that reads two TOML files and a read-only DuckDB file and writes one static HTML page. It uses no model, so the LLM categories apply only to whether the agent could later read what this feature writes; it cannot (F-11). The real risk is markup injection into a page that may be shared, and the design's three layers (escape at build time, no data in script, a hash-based policy) are the right ones. The gaps are in the details the design leaves to build: what the script may do with text, which HTML contexts are allowed, how the policy's hashes are computed, how `dashboard.toml` is checked before the metric layer sees it, how the file is written, and which texts can carry a local path into the page.

## Attack Surface

| Surface | Entry point | Who can reach it | What it can affect |
|---|---|---|---|
| CLI | `dashboard [--as-of DATE]`, `--config` | local user | which curated file opens; where the page is written |
| Config | `dashboard.toml` (new) | local user, or anyone who can commit to the repo | tile titles and requests; text in the page; `where` values and dates that reach the metric layer |
| Config | `metrics.toml` | local user (trusted, checked by `harness/metrics.py:88-131`) | SQL names; descriptions shown in the tooltip (A-3) |
| Config | `harness.toml` `[lake] root`, `[limits]` | local user (trusted) | which folder is read; timeout and row cap |
| Data | curated rows and slice values | whoever wrote the source data (synthetic today) | text in the page: rows, the "Values: ..." list in a refusal (`harness/metric_data.py:37`) |
| Errors | refusals and database errors | metric layer, DuckDB | text in a tile; can carry a path (F-6) |
| Output folder | `dashboards/` | anything that can write the project folder | where the page lands (F-5) |
| Page | inline script: dialogs, copy, switches, tooltip | whoever opens the file | the open page only; the clipboard on a click |
| Shared code | `QueryResult.params`, `metric_data.last_arrival` | the agent's tools use both modules | what the agent's tool output and traces hold (F-8) |

## Asset & Trust-Boundary Inventory

| Data | Classification | Crosses a boundary | Stored | Logged | Sent to a model or used for training |
|---|---|---|---|---|---|
| Curated business data (synthetic) | internal | lake → harness → page → whoever gets the file | `dashboards/as_of=DATE.html`, until rebuilt or deleted | No | No |
| SQL text, parameters, table and column names | internal | harness → page (R-009, by the user's choice) | the page | No | No |
| Tile titles, `where` values, periods | internal, untrusted as markup | `dashboard.toml` → page, → metric layer | the page | whole-file errors on the terminal | No (the monitor's prompt will use the title: F-11) |
| Metric descriptions | internal | `metrics.toml` → page | the page | No | Yes already, in the agent's prompt (metric-layer F-6); unchanged |
| Local paths (project root, lake root, `--config`) | internal | **must not** reach the page (SC-002, F-6) | — | terminal only | No |
| API keys | restricted | never loaded (`D-2`; `load_settings` reads no profile) | — | No | No |
| Switched-off tiles' values | internal | in the page, hidden (D-4, F-7) | the page | No | No |

## Findings

| # | Severity | Category | Reference | Where | Finding | Mitigation |
|---|---|---|---|---|---|---|
| F-1 | Medium | Output: script-side writes | CWE-79 (DOM-based), OWASP A03 | D-17, D-18; "Frontend: the script"; `prototype/v4/index.html:354-363`, `:387`, `:396` | `html.escape` protects what Python writes. The script still moves text: the definition into the tooltip (A-3), each switch's "prepared text" into the paste lines, ranks, "Copied". The prototype does all of this with `innerHTML` and finds elements with a selector built from an id. A browser un-escapes an attribute value when the script reads it, so `data-x="&lt;img ...&gt;"` read and written back with `innerHTML` is live markup. The policy stops the script from running, but not an injected link, form field or fake content. | `dashboard_page.js` writes text only with `textContent`, shows and hides only with the `hidden` attribute or `classList`, and finds elements with `getElementById` or a reference it already holds. It never uses `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, `eval`, `Function`, `setAttribute` with a name starting `on` or equal to `style`, or a selector built from page text. Tile ids are made by the build from the tile's position (`t1`, `t2`, ...), never from the title or metric. A test reads the `.js` file and fails on any of those names. Binds D-17, D-18; the page and script tasks. |
| F-2 | Low | Output: escaping contexts | CWE-79, CWE-116, CWE-838 | D-16, D-19; "Security" bullet SC-001 | "One helper" is right, but `html.escape` is correct only for element text and for a quoted attribute value. It is wrong for an unquoted attribute, a URL attribute, a tag or attribute name, a comment, and anything inside `<script>` or `<style>`. The head (design, Frontend table) lists no `<meta charset>`: without it a browser guesses the encoding of a `file://` page and escaping can be bypassed by an encoding switch. | Rules for `dashboard_page.py`: (1) one function, `html.escape(str(value), quote=True)`, is the only way a value enters the page, and every f-string or join that builds markup takes values only through it; (2) every attribute value is in double quotes; (3) values go only into element text and into `title`-free, non-URL attributes (`aria-label`, `data-*`, `id` from F-1); no value in a comment, tag name, attribute name, `<style>` or `<script>`; (4) `<meta charset="utf-8">` is the first element of `<head>`, and the file is written as UTF-8 bytes; (5) `<title>` holds fixed words and the as-of date only; (6) SQL, parameters, the request and the paste lines go in `<pre>` as escaped text; (7) the `.css` and `.js` files must not contain `</style`, `</script` or `<!--`, checked by a test. Test fixture in F-1's hand-off. Binds D-16, D-17. |
| F-3 | Low | Browser protections: the policy | CWE-693, CWE-1021, OWASP A05 | D-19 | The policy works for a page opened from disk (a meta policy is enforced on `file://`), and it does not affect `<dialog>`, `navigator.clipboard` or `execCommand("copy")`; those depend on a click and on the browser, which OQ-1 checks. Three details are not in the design. (a) A browser hashes the block after turning CRLF into LF; a hash over raw file bytes with CRLF will not match and the page loses its styles and script. (b) The policy only governs what comes after it. (c) `frame-ancestors`, `sandbox` and reporting cannot be set by a meta tag. | (a) Read the `.css` and `.js` as UTF-8, replace `\r\n` and `\r` with `\n`, and hash exactly the string placed between the tags (SHA-256, standard base64). Write the page with no newline translation. (b) Order of `<head>`: charset, then the policy, then title, style, script. (c) Use exactly: `default-src 'none'; script-src 'sha256-…'; style-src 'sha256-…'; base-uri 'none'; form-action 'none'`. No `'unsafe-inline'`, `'unsafe-hashes'`, `data:` or host. `img-src`, `font-src`, `connect-src` and `object-src` fall back to `'none'`, so: system fonts only (no `@font-face`), icons as inline `<svg>` with presentation attributes (no `style=""`, no `url(`). The tooltip is placed with CSS classes or `element.style.setProperty`, which the policy allows; `setAttribute("style", …)` is blocked. Framing is accepted: the page has no action worth a click-jack. Verify adds: the browser console shows no policy violation. Binds D-18, D-19. |
| F-4 | Low | Untrusted input: `dashboard.toml` | CWE-20, CWE-843, CWE-89 (kept closed), CWE-117 | D-12, D-22, D-23; data model table | Bound parameters hold: slice names are allow-listed (`harness/metric_query.py:201-209`), values and dates are `?` (`:144-154`), dates are strictly parsed (`:267-278`). Four gaps around that. (a) D-23 has the dashboard call `metric_data.value_problem` itself. That function puts the slice name into SQL text (`harness/metric_data.py:70-72`) and is safe only because `check_request` ran first (`metric_query.py:44-50`); called on an unchecked `where` it raises `KeyError`, `AttributeError` or `TypeError`, which would stop the whole page (N-4). (b) TOML has its own date type: `from = 2026-04-01` loads as a `date`, and with a time as a `datetime`, which is a `date` subclass (the trap `harness/lake.py:89-92` guards). (c) A title may hold control or direction-changing characters. (d) Whole-file errors print to the terminal; echoing a raw value could redraw it. `tomllib`'s own messages name a line and column and at most one character, so they are safe (checked on Python 3.12.7). | (a) Order per tile, fixed: build the request from typed fields → `check_request` → only if it returns "" → `value_problem` → `run_metric`. Around each tile, catch `Exception` as `harness/tools.py:177-178` does, so nothing a tile raises ends the build. (b) Types checked with `type(x) is`: `metric`, `title`, `period`, `from`, `to` are `str`; `enabled` is `bool`; `where` is left to `check_request`. A `date` or `datetime` for `from` or `to` is that entry's error; no `str(value)` on an unknown type. (c) Title: 1 to 80 characters after trimming and `title.isprintable()`. (d) Any value or key echoed in an error goes through `metric_data.show` (`harness/metric_data.py:64-67`: `repr`, 60 characters); a non-UTF-8 file (`UnicodeDecodeError`) and an unreadable one (`OSError`) are exit 2 on one line; read with `encoding="utf-8"`. Refuse a file over 256 KB before parsing. The 50-tile cap is checked before the first query. Binds D-12, D-22, D-23; the tiles task. |
| F-5 | Low | File writing | CWE-22, CWE-59, CWE-377 | D-10; "Reliability" bullet | No user text can reach the path if it is built from the `date` that `lake.curated_file` returns (`harness/lake.py:62-77`) or `parse_as_of` returns (`:36-47`). The design does not say so, and does not say how the temporary file is named. A fixed temporary name that already exists as a link would be written through to its target. A `dashboards` that is a link sends the page elsewhere; `lake.py` refuses the same case for its folders (`:96-109`, `:170-178`). Low: it needs write access to the project folder. | Path: `root / "dashboards" / f"as_of={as_of.isoformat()}.html"` with `type(as_of) is date`; never from the `--as-of` text or a file name. Refuse, with one line and exit 1, a `dashboards` that is a link or exists and is not a folder. Temporary file: `tempfile.mkstemp(dir=<dashboards>, suffix=".tmp")` (random name, created exclusively, same folder so the move is atomic), written as bytes, then `os.replace`; removed in a `finally` if the build fails. `os.replace` onto an existing link replaces the link, not its target. Binds D-10; the command task. |
| F-6 | Low | Sensitive data: paths in a shared page | CWE-200, CWE-209, OWASP A01 | D-23, D-24; R-010; SC-002 | D-24 keeps the curated file's path out, but two other texts can carry one. (a) R-010 shows "the command that built the page"; taken from `sys.argv` it includes `--config /Users/…`. (b) D-23 treats every `QueryRejected` from `run_metric` as "No data for this period" and shows its text. `run_query` also raises `QueryRejected` for a timeout or any database error, with DuckDB's own message (`harness/sql_runner.py:81-84`), which can name the file's full path and is not "no data". | (a) The header shows a command rebuilt from parsed values: `python -m <version name> dashboard --as-of <date>`; never `sys.argv`, never `--config`. (b) Tell a refusal from a failure without matching text: a failure from `run_query` has `error.__cause__` set (`sql_runner.py:82`, `:84`); a refusal from the checks has none (`metric_query.py:46`, `:52`). A failure gets its own state ("The query failed", with the error's type name only); its full text goes to the terminal, cleaned. Every message shown in a tile is cut to 300 characters. A test asserts the page does not contain the project root, the lake root or the home folder as text, including for a tile whose query fails. Binds D-23, D-24, R-010. Needs the user's word (new state, header text). |
| F-7 | Low | Sensitive data: hidden tiles | CWE-200, CWE-212 | D-4; R-007 | A tile with `enabled = false`, or switched off on the page, is still written into the file with its value, SQL and rows. Someone who switches a tile off and then shares the file has shared that tile. R-007 says such a tile is "off the page"; D-4 (the user's choice) hides it. | Keep D-4 and say it: one line in the Configure panel ("Hidden tiles are still in this file") and one in the README's Dashboard section. Or, if the user prefers, leave `enabled = false` tiles out of the file and keep only page switches as hidden. The user's choice. Binds D-4. |
| F-8 | Info | Shared code | CWE-200 (kept closed) | D-14, D-15 | `QueryResult.params` cannot reach the model or a trace today: the tool output names its fields one by one (`harness/tools.py:199-204`), the trace records that same string (`harness/loop.py:132-133`, `pydantic_agent/tools.py:99`), the answer check copies the object with `replace` (`harness/answer_figures.py:108-110`), and nothing calls `asdict` on a `QueryResult`. For `query_metric` the parameters are the model's own values and dates anyway. `last_arrival` binds its argument (`harness/metric_data.py:50`). | Keep it closed: `params` is the last field with `field(default_factory=list)`; `run_query` stores a copy, `list(params or [])`; nobody serialises a `QueryResult` whole. `last_arrival` is called with a name from `SOURCE_TABLES` only, never text from `dashboard.toml`. Tests: the `query_metric` tool output has exactly today's keys; the existing suite passes with no edited expectation. Binds D-14, D-15. |
| F-9 | Info | Abuse and exhaustion | CWE-400, CWE-770 | D-12; "Performance" bullet | Worst case is about 100 × 10 s if every query times out; the helper queries in `metric_data` (`:50`, `:71`) run outside the timer but read tiny views. A tile without `slice_by` returns one row, so the row cap and page size are bounded. The only one harmed is the user who ran it. | No change. Queries run one after another on one read-only connection opened with `sql_runner.connect` (`harness/sql_runner.py:32-41`), never `duckdb.connect` directly. |
| F-10 | Info | Dependencies | OWASP A06 | D-16, D-18 | Nothing in the design needs a package: `html`, `tomllib`, `hashlib`, `base64`, `tempfile`, `os`, and `html.parser` for tests are in the standard library of the venv's Python 3.12.7. The sage tokens are copied as values; the kit's `components.css` and `tokens.css` hold no `url(`, `@font-face` or `@import`. | No change. If a Lucide icon's path is copied in, keep its licence line (ISC) as a comment in the Python or CSS file. Inter is named in the font list but not embedded. |
| F-11 | Info | AI surface, later readers | LLM01 (indirect), LLM05 | D-25; spec Deferred | The agent cannot read the page or `dashboard.toml`: its connection is confined to the lake root (`harness/sql_runner.py:51-56`) and `dashboards/` is under the project root. Two later features change that picture: the monitor's prompt uses the tile's title (`.sdlc/monitor/prompt.md:31`), and "the agent saving a tile" would make `dashboard.toml` model-written. | No change here. Carried to the monitor's review: a title is untrusted text to that prompt (F-4's length and printable rule helps). `dashboards/` must never be placed under the lake root. |

## Spec Callout Resolution

| Callout | Area | Severity hint (spec) | Resolution | Finding | Reason |
|---|---|---|:-:|:-:|---|
| SC-001 | Markup injection from `dashboard.toml`, data and errors | Medium | Resolved | F-1, F-2, F-3 | Escape at build time, no data in script, hash policy; plus rules for the script's own writes, the allowed contexts and the hash |
| SC-002 | SQL, parameters and source shown in a shared page | Low | Resolved, with two user decisions | F-6, F-7 | File name only (D-24); command text and error text closed; hidden tiles disclosed |
| SC-003 | `dashboard.toml` reaching the metric layer | Low | Resolved | F-4, F-9 | Values stay bound; check order fixed; types, title and size rules; 50-tile cap before any query |

## AI / LLM Risk Assessment

No AI surface: the command calls no model, loads no key and builds no prompt, and nothing it writes can be read by the agent (F-11). LLM01 to LLM10 are N/A for this feature. The one forward link, the monitor's use of a tile title in its prompt, belongs to the monitor's review.

## Mitigation Plan

1. **Script writes (F-1).** `harness/dashboard_page.js`: text only through `textContent`; no HTML-writing call; ids from tile position. Proved by TC-SEC-01 and TC-SEC-02.
2. **Escaping contexts (F-2).** `harness/dashboard_page.py`: one escape function, double-quoted attributes, charset first, fixed `<title>`, no value outside text and plain attributes. Proved by TC-SEC-02, TC-SEC-03.
3. **Policy (F-3).** `dashboard_page.py`: LF-normalised blocks, exact policy string, head order. Proved by TC-SEC-04 and the verify check of the browser console.
4. **`dashboard.toml` (F-4).** `harness/dashboard_tiles.py`, `harness/dashboard.py`: type and title rules, check order, per-tile catch, safe echo, size cap. Proved by TC-SEC-05, TC-SEC-06.
5. **Writing the page (F-5).** `harness/__main__.py` or `dashboard_page.py` (whichever writes): date-built path, folder check, `mkstemp` and `os.replace`. Proved by TC-SEC-07.
6. **Paths in the page (F-6).** `dashboard.py` (failure state), `dashboard_page.py` (header command, message cut). Proved by TC-SEC-08.
7. **Hidden tiles (F-7).** `dashboard_page.py`, `README.md`: the stated line, or leaving them out. Proved by TC-SEC-09.
8. **Shared code (F-8).** `harness/sql_runner.py`, `harness/metric_data.py`. Proved by TC-SEC-10.

## Hand-Off Notes

- **User Flows**: (1) a `dashboard.toml` title holding markup → the page shows it as text; (2) a `where` value holding a quote or SQL → the tile reads "could not be built" with the metric layer's line, other tiles build; (3) a tile whose query fails or times out → "The query failed", other tiles build, exit 0, detail on the terminal; (4) `dashboards` is a link → exit 1, nothing written; (5) a `dashboard.toml` that is not UTF-8, too large or over 50 tiles → exit 2, one line, no page.
- **Test Plan (TC-SEC-...)**:
  - TC-SEC-01 (F-1): the `.js` file contains none of `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, `eval(`, `Function(`, `setAttribute("on`, `setAttribute("style`.
  - TC-SEC-02 (F-1, F-2): build with the hostile fixture below in a title, a `where` value, a metric name, a period, an unknown key and a metric description; parse with `html.parser`; the only `script` and `style` elements are the two hashed blocks, no element or attribute exists that the template does not write (allow-list of tag and attribute names), no attribute starts with `on`, and each hostile string appears as text equal to the input.
  - TC-SEC-03 (F-2): the first element in `<head>` is the charset meta; every tile id matches `t\d+`; the `.css` and `.js` hold no `</style`, `</script`, `<!--`.
  - TC-SEC-04 (F-3): the policy string equals the expected one with hashes recomputed from the parsed blocks; a `.css` fixture with CRLF gives the same hash as its LF form; the policy meta comes before the style and script.
  - TC-SEC-05 (F-4): each wrong type (`title = 5`, `enabled = "no"`, `from = 2026-04-01` unquoted, `where = "x"`, `where = { region = 5 }`, `where = { "region; DROP" = "x" }`) is that tile's error and the page is still written; `value_problem` is never called for an entry `check_request` refused (spy).
  - TC-SEC-06 (F-4): a title with a control character or over 80 characters is that entry's error; a file with an escape character in a key prints an error line holding no raw escape; a non-UTF-8 file exits 2 on one line.
  - TC-SEC-07 (F-5): `dashboards` as a link → exit 1 and the link's target is unchanged; a failed render leaves the old page and no `.tmp` file; the written path equals `as_of=<date>.html` for the date `curated_file` returned.
  - TC-SEC-08 (F-6): with a stubbed `run_query` that raises a database error naming the file's full path, the page holds no project root, lake root or home folder text, and the header command has no `--config`.
  - TC-SEC-09 (F-7): the line about hidden tiles is in the page (or, if the user chooses, a disabled tile's value and SQL are absent).
  - TC-SEC-10 (F-8): `query_metric`'s tool output keys are unchanged; a trace line from an offline run holds no `params`.
  - Existing in the design and kept: sockets blocked, no key set, no `src`, `href`, `url(` or `@import`. Assert these on parsed attributes and on the style block, not on the whole page as a substring, so a title that mentions a web address does not fail the build's test.
- **TDD fixtures**: `HOSTILE = ['<script>alert(1)</script>', '"><img src=x onerror=alert(1)>', "' onmouseover='x", '</pre><a href="https://example.test">x</a>', '</title><base href="//example.test/">', '&lt;b&gt;', '-->', '{{7*7}}', "x' OR '1'='1"]` (titles cut to fit 80 characters); a TOML file with an escape character (`\u001b`), a right-to-left override (`‮`) and a NUL; a `.css` with CRLF; a `run_query` stub raising `QueryRejected(...) from duckdb.IOException("... /abs/path ...")`; a `dashboards` link made in `tmp_path`.
- **Implementation constraints**: one escape function for every value; double-quoted attributes only; no value in `<script>`, `<style>`, a comment, a tag or attribute name or a URL attribute; no `style=""` or `on…=""` attribute; the script holds no data and writes only with `textContent`; ids from position; `check_request` before `value_problem` before `run_metric`; one `try/except Exception` per tile; the path from a `date` object; `mkstemp` in `dashboards/` then `os.replace`; the connection from `sql_runner.connect`; no `SELECT` in the dashboard modules (N-2); echoed values through `metric_data.show`; no `sys.argv` in the page.
- **Code Review additions**: grep the four dashboard modules for any f-string that builds markup without the escape function; grep the `.js` for the names in TC-SEC-01; confirm no `QueryResult` is serialised whole anywhere; confirm `harness/tools.py`, `loop.py`, `answer_gate.py`, `answer_figures.py`, `evals.py` are untouched (N-3); confirm the paste lines are valid TOML for a hostile title (round trip through `tomllib.loads`) if they ever include a title.
- **Verify (OQ-1) additions**: open the built page from disk in the user's browser with the console open: no policy violation, styles applied, copy works or falls back, the tooltip shows a description holding `<b>` as text.

## Design points the reviewer thinks are wrong or incomplete

1. **D-23** calls every `QueryRejected` from `run_metric` "No data for this period". A timeout or database error is not that (F-6), and exceptions other than `QueryRejected` are not covered at all, which leaves N-4 unproven (F-4a).
2. **D-19 and the Frontend table** omit `<meta charset>`, the order of the head, and how the hash is computed (F-2, F-3).
3. **R-010 / the header** does not say where "the command" text comes from (F-6).
4. **The page test** bans `http` as a substring of the page; that fails on harmless text and should be an attribute check (hand-off, TC-SEC list).
5. **D-4 against R-007**: "leaves that tile off the page" and "written into the page hidden" differ for anyone who shares the file (F-7).

## For the user to decide

1. **F-6**: add a sixth tile state, "The query failed", for a timeout or database error (type name on the tile, detail on the terminal), instead of showing it as "No data for this period"? Recommended: yes.
2. **F-6**: the header shows a rebuilt command, `python -m harness dashboard --as-of DATE`, without `--config` or other arguments? Recommended: yes.
3. **F-7**: keep switched-off tiles inside the file with a visible line saying so (recommended), or leave `enabled = false` tiles out of the file?
4. **F-4**: accept the added `dashboard.toml` rules: titles printable only, `from` and `to` as quoted strings only, a 256 KB file cap? Recommended: yes.
5. **F-5**: refuse a `dashboards` folder that is a link, as the lake does for its folders? Recommended: yes.
6. Approve this review so the plan phase can adopt TC-SEC-01 to TC-SEC-10.

## Verdict Rationale

Approve, not Request Changes: there is no High, and the one Medium (F-1) is a rule for the script that the design already points at (D-17: "the script only shows, hides, renumbers and copies"); it changes no user flow. The Low findings add checks and tests but leave the modules, the data model and the command contract as designed, apart from one extra tile state that the user is asked about. Not Block: there is no key, no network, no write outside `dashboards/`, and the data is synthetic on a single-user tool. The approval holds only if the hand-off constraints are taken into `tasks.md` and the TC-SEC cases into the test plan.
