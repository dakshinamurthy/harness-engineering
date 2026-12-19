"""Reading a point: the second script file, the one joined script block, and the docs (chart-output T-004).

E2E-105, TC-141 to TC-145, TC-SEC-11, TC-SEC-17, from technical-design.md D-10, D-11 and amendment SA-1
(security-review.md F-1), and plan decision P-6. Pointer moves and key presses need a browser and are checked
at verify (M-22, M-23); these tests read the script as text and the block as a built page holds it.
"""

import base64
import hashlib
import re
import socket

import pytest

from tests.dashboard_support import MAY_14, METRICS, REPO, UNSET_KEY, built_page, dashboard_project, read_page, run_command
from tests.dashboard_trend_support import read_markers, read_trend_dialogs, read_trends

PAGE_SCRIPT = REPO / "harness" / "dashboard_page.js"
CHART_SCRIPT = REPO / "harness" / "dashboard_charts.js"
STYLES_FILE = REPO / "harness" / "dashboard_page.css"
# monitor E-4 (D-21, SA-2): the third script file of the one block.
MOVED_SCRIPT = REPO / "harness" / "dashboard_moved.js"
SCRIPT_FILES = {"dashboard_page.js": PAGE_SCRIPT, "dashboard_charts.js": CHART_SCRIPT, "dashboard_moved.js": MOVED_SCRIPT}
# The list of tests/test_dashboard_security.py's TC-SEC-01, written out again so it holds for every script (SA-1).
BANNED = ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "Function(",
          'setAttribute("on', 'setAttribute("style', "setAttribute('on", "setAttribute('style",
          "localStorage", "sessionStorage", "document.cookie", "fetch(", "XMLHttpRequest", "WebSocket",
          "import(", "setTimeout(\"", "setTimeout('")
# A name declared at the start of a line is a top-level one: neither file indents its top level.
TOP_LEVEL = re.compile(r"^(?:async\s+)?(?:const|let|var|function|class)\s+([A-Za-z_$][\w$]*)", re.MULTILINE)
POLICY = "default-src 'none'; script-src '{script}'; style-src '{style}'; base-uri 'none'; form-action 'none'"
README_HEADING = "## Dashboard"


def lf(path) -> str:
    return path.read_text(encoding="utf-8").replace("\r\n", "\n").replace("\r", "\n")


def sha256_name(block: str) -> str:
    return "sha256-" + base64.b64encode(hashlib.sha256(block.encode("utf-8")).digest()).decode("ascii")


@pytest.fixture
def project(tmp_path, curated_lake, monkeypatch):
    """A project folder the command runs in, with no key set."""
    folder = (tmp_path / "project").resolve()
    dashboard_project(folder, curated_lake)
    monkeypatch.delenv(UNSET_KEY, raising=False)
    monkeypatch.chdir(folder)
    return folder


@pytest.fixture
def page_html(monkeypatch, project) -> str:
    """The page the command builds as of 2026-05-14."""
    assert run_command(monkeypatch, "dashboard", "--as-of", MAY_14.isoformat()) == 0
    return built_page(project, MAY_14).read_text(encoding="utf-8")


def assert_builds_no_markup(script: str) -> None:
    """TC-SEC-01's rule, for any script text."""
    assert script.strip()
    for banned in BANNED:
        assert banned not in script, banned
    for call in re.findall(r"querySelector(?:All)?\(([^)]*)\)", script):
        assert re.fullmatch(r'"[^"`+$]*"', call.strip()), call
    assert "`" not in script, "no template string, so no text is put together into a selector or markup"
    for ender in ("</style", "</script", "<!--"):
        assert ender not in script.lower(), ender


# TC-SEC-11: each script file
@pytest.mark.parametrize("name", SCRIPT_FILES)
def test_each_script_file_builds_no_markup_and_cannot_end_its_block(name):
    assert_builds_no_markup(lf(SCRIPT_FILES[name]))


# TC-SEC-11: the block as a built page holds it
def test_the_script_block_of_a_built_page_builds_no_markup_and_sets_two_places_only(page_html):
    (block,) = read_page(page_html).scripts
    assert_builds_no_markup(block)
    # Only the two places the definition is put at are ever set as a style, and only by name, across both files.
    assert sorted(re.findall(r'style\.setProperty\("([a-z]+)"', block)) == ["left", "top"]
    assert block.count("style.") == 2 and block.count("setProperty") == 2


# TC-SEC-11, SA-1, SA-2 (e): what the chart script may not use at all, even in a comment
def test_the_chart_script_sets_classes_and_text_only():
    script = lf(CHART_SCRIPT)
    for banned in ("setAttribute", "style", "querySelector", ".hidden", "createElement", "cssText", "dataset",
                   "appendChild", "append(", "cloneNode", "showModal"):
        assert banned not in script, banned
    # Everything it writes: a class on a marker and the reading line's text.
    assert set(re.findall(r"classList\.(\w+)", script)) == {"add", "remove", "contains"}
    assert script.count("textContent =") == 2, "the label is copied in one place and emptied in one place"


# TC-SEC-17
def test_no_top_level_name_is_declared_in_both_script_files():
    page_names, chart_names, moved_names = (TOP_LEVEL.findall(lf(path)) for path in (PAGE_SCRIPT, CHART_SCRIPT,
                                                                                   MOVED_SCRIPT))
    assert len(page_names) > 15 and len(chart_names) > 3
    # monitor E-4: each file's names are unique, and no name is declared in any two of the three files.
    for names in (page_names, chart_names, moved_names):
        assert len(set(names)) == len(names), names
    for first, second in ((page_names, chart_names), (page_names, moved_names), (chart_names, moved_names)):
        assert not set(first) & set(second), set(first) & set(second)


# TC-142
def test_the_one_script_block_is_the_two_files_joined_by_one_line_break(page_html):
    page = read_page(page_html)
    assert page.tags.count("script") == 1 and page.tags.count("style") == 1
    (block,), (style,) = page.scripts, page.styles
    assert block == lf(PAGE_SCRIPT) + "\n" + lf(CHART_SCRIPT) + "\n" + lf(MOVED_SCRIPT)
    assert lf(PAGE_SCRIPT).endswith(";\n") and not lf(CHART_SCRIPT).startswith("\n")
    # monitor E-4: the chart script ends with a line break too, before the moved script's first line.
    assert lf(CHART_SCRIPT).endswith("\n") and not lf(MOVED_SCRIPT).startswith("\n")
    (policy,) = [attributes["content"] for tag, attributes in page.head
                 if tag == "meta" and attributes.get("http-equiv") == "Content-Security-Policy"]
    assert policy == POLICY.format(script=sha256_name(block), style=sha256_name(style))


# TC-143
def test_the_chart_script_reads_a_point_with_the_pointer_and_the_arrow_keys():
    script = lf(CHART_SCRIPT)
    assert 0 < len(script.splitlines()) <= 300
    for needed in ('"pointermove"', '"pointerout"', '"focusin"', '"focusout"', '"keydown"', '"ArrowLeft"',
                   '"ArrowRight"', 'getAttribute("data-label")', "textContent", "classList.add", "classList.remove",
                   'getElementsByClassName("marker")', 'getElementsByClassName("reading")', "getBoundingClientRect",
                   "clientX"):
        assert needed in script, needed
    # D-17, SA-1: it holds no data. Nothing of a tile, a metric or a date is written in it.
    for name in METRICS:
        assert name not in script, name
    for metric in METRICS.values():
        assert metric.description not in script
    assert not re.search(r"\d{4}", script), "no year and no other long number"
    for word in ("revenue", "orders", "customers", "duckdb", "as_of", "Jan", "Feb"):
        assert word not in script, word


# TC-143: it holds no data (the built page's titles and values)
def test_the_chart_script_holds_no_title_or_value_of_the_built_page(page_html):
    script = lf(CHART_SCRIPT)
    tiles = read_page(page_html).tiles
    assert len(tiles) == 11
    for tile in tiles:
        assert tile["title"].strip() not in script, tile["title"]
        assert tile["value"].strip() not in script, tile["value"]


# TC-141
def test_every_chart_has_a_marker_per_month_with_a_value_a_tab_stop_and_an_empty_reading_line(monkeypatch, project):
    gap = '[[tile]]\nmetric = "gross_revenue"\nenabled = false\n'
    (project / "dashboard.toml").write_text(gap, encoding="utf-8")
    assert run_command(monkeypatch, "dashboard", "--as-of", MAY_14.isoformat()) == 0
    html = built_page(project, MAY_14).read_text(encoding="utf-8")
    cards, popups = read_trends(html), list(read_trend_dialogs(html).values())
    assert len(cards) == len(popups) == 11
    for card, popup in zip(cards, popups):
        (table,) = popup["tables"]
        # The label is the month and the value exactly as the pop-up's table row prints them.
        labels = [f"{month}: {value}" for month, value in table["rows"] if value != "No rows"]
        assert len(labels) == 4
        (small,), (full,) = read_markers(card["inside"]), read_markers(popup["elements"])
        for chart, height in ((small, 56.0), (full, 260.0)):
            assert chart["tabindex"] == "0" and chart["role"] == "img"
            assert chart["after"] == ("p", {"class": "reading", "aria-live": "polite"}), \
                "the reading line is right after its chart"
            assert [marker["data-label"] for marker in chart["markers"]] == labels
            assert_markers_stand_on_their_months(chart["markers"], height)
        assert popup["reading"] == [""]
    # Each of the 22 reading lines is empty, has no role and sits right after its chart (SA-6: it is not `status`).
    # Review CR-6: each is a polite live region, and nothing else on the page is one by this attribute.
    assert html.count('</svg>\n<p class="reading" aria-live="polite"></p>') == html.count('class="reading"') == 22
    assert html.count("aria-live") == 22
    assert html.count("<svg class=\"chart") == html.count('tabindex="0"') == html.count("tabindex") == 22


# Review CR-6: a screen reader is told the reading the script writes, and the script still writes only text
def test_the_reading_line_is_a_polite_live_region_the_script_only_writes_text_to():
    from tests.test_dashboard_charts import drawn, hand_built, only_card, only_popup

    html = hand_built(drawn([1.0, 2.0, 3.0, 4.5]))
    for part in (only_card(html)["inside"], only_popup(html)["elements"]):
        (reading,) = [attributes for _, attributes in part if attributes.get("class") == "reading"]
        # Polite, never assertive: a reading must not cut off what is being said. No role: SA-6 keeps the one
        # `status` line for the copy code.
        assert reading == {"class": "reading", "aria-live": "polite"}
    script = lf(CHART_SCRIPT)
    assert "aria-live" not in script and "setAttribute" not in script
    assert script.count("reading.textContent = ") == 2


def assert_markers_stand_on_their_months(markers: list, height: float) -> None:
    """Each marker is only its label, one vertical line and one dot, both on the same month (SA-1, SA-2)."""
    across = []
    for marker in markers:
        assert set(marker) == {"class", "data-label", "cross", "point"} and marker["class"] == "marker"
        (cross,), (point,) = marker["cross"], marker["point"]
        assert set(cross) == {"class", "x1", "x2", "y1", "y2"} and set(point) == {"class", "cx", "cy", "r"}
        # The marker is symmetric about its month: the script reads the month's place from its middle.
        assert cross["x1"] == cross["x2"] == point["cx"]
        assert 0 <= float(cross["y1"]) < float(point["cy"]) < float(cross["y2"]) <= height
        across.append(float(point["cx"]))
    assert across == sorted(across) and len(set(across)) == len(across), "in month order, left to right"


# TC-141, D-5: a gap has no marker, so the arrow keys skip it (P-9 (c)); a hostile title cannot reach a label
def test_a_gap_has_no_marker_and_a_label_holds_a_month_and_a_number_only():
    from tests.test_dashboard_charts import drawn, hand_built, only_card, only_popup

    hostile = '"><img src=x onerror=alert(1)>'
    html = hand_built(drawn([1.0, None, 3.0, 4.5]), title=hostile)
    (small,), (full,) = read_markers(only_card(html)["inside"]), read_markers(only_popup(html)["elements"])
    for chart in (small, full):
        assert [marker["data-label"] for marker in chart["markers"]] == ["Jan 2026: 1.00", "Mar 2026: 3.00",
                                                                         "Apr 2026: 4.50"]
        assert chart["aria-label"] == f"{hostile} by month, 3 points, latest 4.50"
    # The lone month before the gap and the latest month keep their own dots; a marker's dot is a third kind.
    places = [marker["point"][0]["cx"] for marker in small["markers"]]
    assert places == ["6.0", "176.7", "262.0"]


# P-6: a marker is hidden by a class that keeps its place on screen
def test_a_marker_is_hidden_by_visibility_and_shown_by_the_class_on():
    styles = lf(STYLES_FILE)
    (hidden,) = re.findall(r"\.chart \.marker \{([^}]*)\}", styles)
    (shown,) = re.findall(r"\.chart \.marker\.on \{([^}]*)\}", styles)
    assert "visibility: hidden" in hidden and "display" not in hidden
    assert "visibility: visible" in shown
    assert re.search(r"\.reading\b", styles) and "min-height" in re.findall(r"\.reading \{([^}]*)\}", styles)[0]
    # The class the script adds is the one the styles show a marker by.
    script = lf(CHART_SCRIPT)
    assert 'const SHOWN = "on";' in script
    assert "classList.add(SHOWN)" in script and "classList.remove(SHOWN)" in script
    assert "url(" not in styles.lower()


def refusing(called: list, name: str):
    def refuse(*arguments, **named):
        called.append(name)
        raise AssertionError(f"{name} was called while building the dashboard")
    return refuse


# E2E-105
def test_the_finished_page_is_built_with_no_config_model_or_socket(monkeypatch, project, capsys):
    called = []
    monkeypatch.setattr("harness.__main__.load_config", refusing(called, "load_config"))
    monkeypatch.setattr("harness.app.open_session", refusing(called, "open_session"))
    monkeypatch.setattr("pydantic_agent.app.open_model", refusing(called, "open_model"))
    monkeypatch.setattr(socket, "socket", refusing(called, "socket.socket"))
    assert run_command(monkeypatch, "dashboard", "--as-of", "2026-05-14") == 0
    printed = capsys.readouterr()
    assert called == [] and printed.err == ""
    assert printed.out.splitlines() == [str(built_page(project, MAY_14))], "no trend line is printed"
    html = built_page(project, MAY_14).read_text(encoding="utf-8")
    page = read_page(html)
    assert [card["areas"] for card in read_trends(html)] == [["drawn"]] * 11
    assert len(read_trend_dialogs(html)) == 11
    assert page.tags.count("script") == 1 and page.tags.count("style") == 1
    (block,), (style,) = page.scripts, page.styles
    (policy,) = [attributes["content"] for tag, attributes in page.head
                 if tag == "meta" and attributes.get("http-equiv") == "Content-Security-Policy"]
    assert policy == POLICY.format(script=sha256_name(block), style=sha256_name(style))
    # monitor E-4: the block starts with the page script, holds the chart script and ends with the moved script.
    assert block.startswith(lf(PAGE_SCRIPT)) and lf(CHART_SCRIPT) in block and block.endswith(lf(MOVED_SCRIPT))


@pytest.fixture(scope="module")
def section() -> str:
    """The README's Dashboard section: from its heading to the next heading of the same level."""
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    assert readme.count(README_HEADING + "\n") == 1
    return readme.split(README_HEADING + "\n", 1)[1].split("\n## ", 1)[0]


# TC-144
def test_the_readme_describes_the_line_the_trend_pop_up_and_the_printed_count(section):
    assert "### Trends" in section
    trends = section.split("### Trends\n", 1)[1].split("\n### ", 1)[0]
    for needed in ("complete month", "last 12", "is still open and is not drawn", "Trend button",
                   "table of every month", "Copy query", "arrow keys", "Not enough complete months for a trend",
                   "Trend could not be drawn", "1 trend could not be drawn", "N trends could not be drawn",
                   "exits 0", "No rows", "does not start at zero"):
        assert needed in trends, needed
    # The rest of the section is as it was.
    assert "### `dashboard.toml`" in section and "### Switching tiles on the page" in section


# TC-145
def test_the_architecture_map_describes_the_two_new_modules_and_the_trend_pop_up():
    rows = (REPO / "docs" / "architecture.md").read_text(encoding="utf-8").splitlines()
    (trends,) = [row for row in rows if row.startswith("| `harness/dashboard_trends.py` |")]
    (charts,) = [row for row in rows if row.startswith("| `harness/dashboard_charts.py` (with `dashboard_charts.js`) |")]
    (dialogs,) = [row for row in rows if row.startswith("| `harness/dashboard_dialogs.py` |")]
    assert "The Query and Trend pop-ups" in dialogs
    assert "by complete month" in trends and "SVG" in charts
    depends = {row: [name.strip() for name in row.rstrip("|").rsplit("|", 1)[1].split(",")] for row in (trends, charts)}
    # What each module really imports from the project (harness/dashboard_trends.py, harness/dashboard_charts.py).
    assert depends[trends] == ["lake", "sql_runner", "dashboard_tiles", "dashboard_periods"]
    assert depends[charts] == ["dashboard_trends", "dashboard_periods", "dashboard_dialogs"]
    names = [row.split("|")[1].strip() for row in rows if row.startswith("| `harness/dashboard")]
    assert names.index("`harness/dashboard_page.py` (with `dashboard_page.css`, `dashboard_page.js`)") > names.index(
        "`harness/dashboard_charts.py` (with `dashboard_charts.js`)") > names.index("`harness/dashboard_trends.py`")


# Review CR-1: the three older rows whose files this feature gave a new import
def test_the_architecture_map_lists_what_the_tiles_the_dashboard_and_the_page_now_import():
    rows = (REPO / "docs" / "architecture.md").read_text(encoding="utf-8").splitlines()
    (tiles,) = [row for row in rows if row.startswith("| `harness/dashboard_tiles.py` |")]
    (dashboard,) = [row for row in rows if row.startswith("| `harness/dashboard.py` |")]
    (page,) = [row for row in rows if row.startswith("| `harness/dashboard_page.py` (with ")]
    depends = {row: [name.strip() for name in row.rstrip("|").rsplit("|", 1)[1].split(",")]
               for row in (tiles, dashboard, page)}
    # What each module really imports from the project (the three files' own import lines).
    assert depends[tiles] == ["config", "metrics", "metric_data", "sql_runner"]
    assert depends[dashboard] == ["config", "lake", "metrics", "metric_query", "metric_data", "sql_runner",
                                  "dashboard_tiles", "dashboard_periods", "dashboard_trends"]
    # monitor E-5: the page also imports the two modules of the What moved card.
    assert depends[page] == ["metrics", "dashboard", "dashboard_dialogs", "dashboard_panel", "dashboard_trends",
                             "dashboard_charts", "dashboard_moved", "dashboard_moved_card"]
