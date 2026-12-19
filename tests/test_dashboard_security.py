"""The page is locked down: its script builds no markup, hostile text stays text, the policy names both blocks
(dashboard-tile T-004).

TC-SEC-01, TC-SEC-02a, TC-SEC-03, TC-SEC-04, TC-SEC-10, from security-review.md findings F-1, F-2, F-3 and F-8.
The hashes are worked out here from the parsed page, never taken from dashboard code.
"""

import base64
import hashlib
import html as html_text
import json
import re
from datetime import date

import pytest

import harness.dashboard_page
from harness import metric_data
from harness.dashboard import Dashboard, TileResult
from harness.dashboard_page import render_page
from harness.dashboard_periods import Period
from harness.dashboard_tiles import Tile
from harness.sql_runner import QueryResult, connect
from harness.tools import Toolbox
from tests.dashboard_support import (APRIL_30, HOSTILE, MAY_14, METRICS, REPO, UNSET_KEY, built_page,
                                     dashboard_project, read_dialogs, read_page, run_command)
from tests.test_pydantic_tools import DECLINE, EMEA_MARCH, run_scripted
from tests.pydantic_support import tool_calls

STYLES_FILE = REPO / "harness" / "dashboard_page.css"
SCRIPT_FILE = REPO / "harness" / "dashboard_page.js"
# chart-output E-1 (D-11, SA-1): the second script file, joined after the first in the page's one script block.
CHART_SCRIPT_FILE = REPO / "harness" / "dashboard_charts.js"
# monitor E-1 (D-21, SA-2): the third script file, joined after the chart script in the same block.
MOVED_SCRIPT_FILE = REPO / "harness" / "dashboard_moved.js"
APRIL = Period(date(2026, 4, 1), date(2026, 4, 30), "last complete month", "April 2026", "month",
               date(2026, 3, 1), date(2026, 3, 31), "March 2026")
# Everything the page's template writes (TC-SEC-02a): a tag or attribute outside these came from a value.
ALLOWED_TAGS = {"html", "head", "meta", "title", "style", "script", "body", "main", "h1", "h2", "h3", "p", "strong",
                "code", "div", "section", "span", "button", "dialog", "pre", "table", "thead", "tbody", "tr", "th",
                "td"}
ALLOWED_ATTRIBUTES = {"lang", "charset", "http-equiv", "content", "name", "class", "id", "data-status",
                      "aria-labelledby", "hidden", "type", "aria-haspopup", "aria-controls", "role", "disabled"}
# T-005 adds the Configure panel's switches and the info icon to the template (TC-SEC-02b): these and no others.
ALLOWED_TAGS |= {"ul", "li", "input", "label", "svg", "circle", "path"}
ALLOWED_ATTRIBUTES |= {"aria-expanded", "aria-label", "aria-describedby", "aria-hidden", "autocomplete", "checked",
                       "for", "data-definition", "data-lines-on", "data-lines-off", "data-empty", "viewbox", "width",
                       "height", "cx", "cy", "r", "d"}
# chart-output E-1: the closed set the charts add, each task adding only what it writes. T-002: the line area's state.
ALLOWED_ATTRIBUTES |= {"data-trend"}
# T-003: the full chart's level lines and its printed values and months.
ALLOWED_TAGS |= {"line", "text"}
ALLOWED_ATTRIBUTES |= {"x", "y", "x1", "x2", "y1", "y2"}
# T-004: each month's marker with its label, and a chart that the Tab key reaches.
ALLOWED_TAGS |= {"g"}
ALLOWED_ATTRIBUTES |= {"data-label", "tabindex"}
# Review CR-6: the line a point is read on is a polite live region, so a screen reader says the new reading.
ALLOWED_ATTRIBUTES |= {"aria-live"}
# The ids of the page contract that do not come from a tile's position (test-plan.md).
# monitor E-2: the What moved card has the fixed id "moved" on every page.
FIXED_IDS = {"built", "ignored", "configure", "config", "paste", "definition", "moved"}
POLICY = "default-src 'none'; script-src '{script}'; style-src '{style}'; base-uri 'none'; form-action 'none'"


@pytest.fixture
def project(tmp_path, curated_lake, monkeypatch):
    """A project folder the command runs in, with no key set."""
    folder = (tmp_path / "project").resolve()
    dashboard_project(folder, curated_lake)
    monkeypatch.delenv(UNSET_KEY, raising=False)
    monkeypatch.chdir(folder)
    return folder


def build(monkeypatch, capsys, project, tiles_text: str = "") -> tuple:
    """Build as of 2026-05-14; returns (the page's text, the error stream's lines)."""
    if tiles_text:
        (project / "dashboard.toml").write_text(tiles_text, encoding="utf-8")
    assert run_command(monkeypatch, "dashboard", "--as-of", MAY_14.isoformat()) == 0
    return built_page(project, MAY_14).read_text(encoding="utf-8"), capsys.readouterr().err.splitlines()


def toml_string(text: str) -> str:
    """A TOML basic string; JSON's quoting is the same for these characters."""
    return json.dumps(text)


def sha256_name(block: str) -> str:
    return "sha256-" + base64.b64encode(hashlib.sha256(block.encode("utf-8")).digest()).decode("ascii")


def policy_of(page) -> str:
    (policy,) = [attributes["content"] for tag, attributes in page.head
                 if tag == "meta" and attributes.get("http-equiv") == "Content-Security-Policy"]
    return policy


def assert_only_the_templates_markup(html: str) -> None:
    """TC-SEC-02a: nothing a value wrote became a tag, an attribute, a script or a style."""
    page = read_page(html)
    assert set(page.tags) <= ALLOWED_TAGS, set(page.tags) - ALLOWED_TAGS
    assert page.attribute_names <= ALLOWED_ATTRIBUTES, page.attribute_names - ALLOWED_ATTRIBUTES
    assert not [name for name in page.attribute_names if name.startswith("on")]
    assert page.tags.count("script") == 1 and page.tags.count("style") == 1
    (script,), (style,) = page.scripts, page.styles
    assert policy_of(page) == POLICY.format(script=sha256_name(script), style=sha256_name(style))
    joined = "\n".join(path.read_text(encoding="utf-8") for path in (SCRIPT_FILE, CHART_SCRIPT_FILE, MOVED_SCRIPT_FILE))
    assert script == joined and style == STYLES_FILE.read_text(encoding="utf-8")


# TC-SEC-01
def test_the_script_never_builds_markup_stores_anything_or_reaches_outside():
    script = SCRIPT_FILE.read_text(encoding="utf-8")
    for banned in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "Function(",
                   'setAttribute("on', 'setAttribute("style', "setAttribute('on", "setAttribute('style",
                   "localStorage", "sessionStorage", "document.cookie", "fetch(", "XMLHttpRequest", "WebSocket",
                   "import(", "setTimeout(\"", "setTimeout('"):
        assert banned not in script, banned
    # A selector is a fixed word, never put together from page text.
    for call in re.findall(r"querySelector(?:All)?\(([^)]*)\)", script):
        assert re.fullmatch(r'"[^"`+$]*"', call.strip()), call
    assert "`" not in script, "no template string, so no text is put together into a selector or markup"
    # What it does do (acceptance criteria): text through textContent, the two fixed lines, focus returned.
    for needed in ("textContent", "showModal", "getElementById", "navigator.clipboard", 'execCommand("copy")',
                   '"Copied"', '"Could not copy; the query is selected, press Ctrl or Cmd+C"', ".focus()"):
        assert needed in script, needed


# TC-SEC-02a (a)
def test_a_hostile_title_is_shown_as_text(monkeypatch, capsys, project):
    entries = "".join(f'[[tile]]\nmetric = "net_revenue"\ntitle = {toml_string(title[:80])}\n' for title in HOSTILE)
    html, errors = build(monkeypatch, capsys, project, entries)
    assert errors == []
    assert_only_the_templates_markup(html)
    page, dialogs = read_page(html), read_dialogs(html)
    assert len(page.tiles) == 11 + len(HOSTILE)
    extra = [tile for tile in page.tiles if tile["title"] in HOSTILE]
    assert sorted(tile["title"] for tile in extra) == sorted(HOSTILE)
    for tile in extra:
        assert dialogs[f"{tile['id']}-query"]["heading"] == f"{tile['title']} · as of 2026-05-14"
        assert tile["value"].strip()


def hand_built(**more) -> str:
    """The page of one hand-built result."""
    result = TileResult(tile=Tile(key="Hand built", title="Hand built", metric="net_revenue"), period=APRIL, **more)
    dashboard = Dashboard(as_of=MAY_14, last_arrival=APRIL_30, curated_name="as_of=2026-05-14.duckdb",
                          results=(result,))
    return render_page(dashboard, METRICS, "pydantic_agent")


# TC-SEC-02a (b): row values and column names
def test_hostile_rows_and_column_names_are_shown_as_text():
    query = QueryResult(HOSTILE[0], list(HOSTILE), [tuple(HOSTILE), tuple(reversed(HOSTILE))], False, 0.0,
                        params=list(HOSTILE))
    html = hand_built(status="ok", value=1.0, queries=(query,))
    assert_only_the_templates_markup(html)
    (dialog,) = read_dialogs(html).values()
    (table,) = dialog["tables"]
    assert table["columns"] == HOSTILE and table["rows"] == [HOSTILE, list(reversed(HOSTILE))]
    assert dialog["sql"] == [HOSTILE[0]]
    assert json.loads(dialog["params"][0].removeprefix("Parameters: ")) == HOSTILE


# TC-SEC-02a (b): a warning, a refusal sentence and a failure kind
@pytest.mark.parametrize("status", ["incomplete", "refused", "failed"])
@pytest.mark.parametrize("hostile", HOSTILE)
def test_a_hostile_message_is_shown_as_text(status, hostile):
    value = 1.0 if status == "incomplete" else None
    html = hand_built(status=status, value=value, message=hostile)
    assert_only_the_templates_markup(html)
    (tile,) = read_page(html).tiles
    assert tile["note"].endswith(hostile)
    (dialog,) = read_dialogs(html).values()
    if status != "incomplete":
        assert dialog["none"][0].endswith(hostile)


# TC-SEC-02a (c)
@pytest.mark.parametrize("entry", [
    'metric = "net_revenue"\ntitle = "Where {number}"\nwhere = {{ region = {hostile} }}',
    'metric = {hostile}\ntitle = "Metric {number}"',
    'metric = "net_revenue"\ntitle = "Period {number}"\nperiod = {hostile}',
    'metric = "net_revenue"\ntitle = "Key {number}"\n{hostile} = "x"',
], ids=["where value", "metric name", "period", "unknown key"])
def test_a_hostile_entry_is_ignored_and_its_text_reaches_the_terminal_quoted_only(monkeypatch, capsys, project, entry):
    entries = "".join("[[tile]]\n" + entry.format(number=number, hostile=toml_string(hostile)) + "\n"
                      for number, hostile in enumerate(HOSTILE, start=1))
    html, errors = build(monkeypatch, capsys, project, entries)
    assert_only_the_templates_markup(html)
    page = read_page(html)
    assert len(page.tiles) == 11
    assert page.texts["ignored"] == f"{len(HOSTILE)} entries in dashboard.toml were ignored"
    for hostile in HOSTILE:
        assert hostile not in html and hostile not in html_text.unescape(html), hostile
    assert len(errors) == len(HOSTILE)
    for number, (line, hostile) in enumerate(zip(errors, HOSTILE), start=1):
        quoted = metric_data.show(hostile)
        assert line.startswith(f"pydantic_agent: dashboard.toml entry {number} ignored: ")
        assert quoted in line and hostile not in line.replace(quoted, ""), line
        assert line.isprintable()


# TC-SEC-03
def test_the_head_is_in_order_and_ids_come_from_positions(monkeypatch, capsys, project):
    entries = "".join(f'[[tile]]\nmetric = "net_revenue"\ntitle = {toml_string(title)}\n' for title in HOSTILE)
    html, _ = build(monkeypatch, capsys, project, entries + '[[tile]]\nmetric = "unit_sold"\n')
    page = read_page(html)
    assert [tag for tag, _ in page.head][:5] == ["meta", "meta", "title", "style", "script"]
    assert page.head[0] == ("meta", {"charset": "utf-8"})
    assert page.head[1][1]["http-equiv"] == "Content-Security-Policy"
    assert re.search(r"<title>Business dashboard as of 2026-05-14</title>", html)
    assert html.count("<title>") == 1
    ids = [attributes["id"] for _, attributes in page.elements if "id" in attributes]
    assert len(ids) > 40
    for element_id in ids:
        assert element_id in FIXED_IDS or re.fullmatch(r"t\d+(-[a-z-]+)?", element_id), element_id
    for attribute in ("aria-controls", "aria-labelledby"):
        for _, attributes in page.elements:
            if attribute in attributes:
                assert re.fullmatch(r"t\d+(-[a-z-]+)?", attributes[attribute]), attributes


# TC-SEC-03
@pytest.mark.parametrize("path", [STYLES_FILE, SCRIPT_FILE], ids=["css", "js"])
def test_the_style_and_script_files_cannot_end_their_own_block(path):
    text = path.read_text(encoding="utf-8").lower()
    for ender in ("</style", "</script", "<!--"):
        assert ender not in text, ender


# TC-SEC-04
def test_the_policy_names_the_two_blocks_by_their_hashes(monkeypatch, capsys, project):
    html, _ = build(monkeypatch, capsys, project)
    page = read_page(html)
    (script,), (style,) = page.scripts, page.styles
    assert script.strip() and style.strip()
    assert policy_of(page) == POLICY.format(script=sha256_name(script), style=sha256_name(style))
    names = [tag for tag, _ in page.head]
    assert names.index("meta", 1) == 1 and page.head[1][1].get("http-equiv") == "Content-Security-Policy"
    assert 1 < names.index("style") < names.index("script")
    for loose in ("unsafe-inline", "unsafe-hashes", "unsafe-eval", "data:", "http", "*"):
        assert loose not in policy_of(page), loose
    # The page is written with no newline translation, so the bytes on disk hash the same.
    raw = built_page(project, MAY_14).read_bytes()
    assert b"\r" not in raw and raw.decode("utf-8") == html


# TC-SEC-04: line ends are made the same before the block is hashed and placed
@pytest.mark.parametrize("name", ["STYLES_FILE", "SCRIPT_FILE"])
@pytest.mark.parametrize("line_end", ["\r\n", "\r"])
def test_a_file_with_other_line_ends_gives_the_same_block_and_hash(monkeypatch, tmp_path, name, line_end):
    real = getattr(harness.dashboard_page, name)
    as_lf = real.read_text(encoding="utf-8")
    assert "\r" not in as_lf and as_lf.count("\n") > 10
    fixture = tmp_path / real.name
    fixture.write_bytes(as_lf.replace("\n", line_end).encode("utf-8"))
    expected = read_page(hand_built(status="not_yet", message="No complete month yet"))
    monkeypatch.setattr(harness.dashboard_page, name, fixture)
    page = read_page(hand_built(status="not_yet", message="No complete month yet"))
    assert page.styles == expected.styles and page.scripts == expected.scripts
    assert policy_of(page) == policy_of(expected)
    assert policy_of(page) == POLICY.format(script=sha256_name(page.scripts[0]), style=sha256_name(page.styles[0]))


# TC-SEC-10
def test_the_agents_tool_output_and_trace_do_not_gain_the_parameters(tmp_path, curated_lake, limits):
    connection = connect(curated_lake[MAY_14])
    try:
        toolbox = Toolbox(connection, limits, METRICS, MAY_14)
        outcome = toolbox.call("query_metric", EMEA_MARCH)
        assert not outcome.is_error
        assert list(json.loads(outcome.content)) == ["query_id", "metric", "columns", "row_count", "truncated",
                                                     "preview", "warnings", "seconds"]
        assert toolbox.queries["q1"].params, "the parameters are recorded on the result, for the dashboard"
        turns = [tool_calls(("query_metric", EMEA_MARCH)), tool_calls(("cannot_answer", DECLINE))]
        _, events, model = run_scripted(tmp_path, Toolbox(connection, limits, METRICS, MAY_14), turns)
    finally:
        connection.close()
    (result,) = [event for event in events if event["kind"] == "tool_result"]
    assert list(json.loads(result["output"])) == list(json.loads(outcome.content))
    trace_text = "\n".join(json.dumps(event) for event in events)
    assert "params" not in trace_text
    assert all("params" not in str(request) for request in model.requests)
