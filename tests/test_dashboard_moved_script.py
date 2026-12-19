"""The third script file: the highlight and the focus, and the one hashed block of a page with rows (monitor T-005).

TC-246, TC-SEC-208 (R-010; D-21; SA-2; goal-contract I-12). Clicks and focus need a browser and are checked at
verify (M-32 to M-34); these tests read the script as text and the block as a built page with rows holds it.
The banned names, the block enders and the names declared in two files are the existing tests' own, through
E-1, E-3 and E-4 (tests/test_dashboard_chart_script.py, tests/test_dashboard_security.py).
"""

import re

from tests.dashboard_support import METRICS, REPO, read_page
from tests.monitor_support import april_15_lake  # noqa: F401
from tests.test_dashboard_chart_script import POLICY, TOP_LEVEL, assert_builds_no_markup, lf, sha256_name
from tests.test_dashboard_moved import april_project, dashboard, monitor, refused  # noqa: F401

PAGE_SCRIPT = REPO / "harness" / "dashboard_page.js"
CHART_SCRIPT = REPO / "harness" / "dashboard_charts.js"
MOVED_SCRIPT = REPO / "harness" / "dashboard_moved.js"


# TC-246 (R-010, D-21, SA-2)
def test_tc246_the_moved_script_finds_by_id_changes_a_class_and_moves_focus_only():
    script = lf(MOVED_SCRIPT)
    assert 0 < len(script.splitlines()) <= 300
    for needed in ('addEventListener("click"', "getElementById(", "classList.add(", "classList.remove(",
                   ".focus()", 'getAttribute("data-tile")', 'getAttribute("data-rows")', '"highlight"'):
        assert needed in script, needed
    for banned in ("textContent", "innerText", "nodeValue", "querySelector", "closest", "innerHTML", "style",
                   "setAttribute", "dataset", "createElement", "appendChild", "getElementsBy"):
        assert banned not in script, banned
    # It reads the two id attributes and no other.
    assert set(re.findall(r'getAttribute\("([^"]+)"\)', script)) == {"data-tile", "data-rows"}
    # The one class it adds and removes.
    assert set(re.findall(r"classList\.(?:add|remove)\(([^)]*)\)", script)) == {"HIGHLIGHT"}
    assert re.search(r'^const HIGHLIGHT = "highlight";$', script, re.MULTILINE)


def test_tc246_the_moved_script_holds_no_data():
    script = lf(MOVED_SCRIPT)
    for name in METRICS:
        assert name not in script, name
    assert not re.search(r"\b(19|20)\d\d\b", script), "no year"
    for words in ("Net revenue", "What moved", "Show tile"):
        assert words not in script, words
    assert_builds_no_markup(script)


# TC-SEC-208 (F-2, SA-2; CWE-693): the block of a built page with rows
def test_tc_sec208_a_page_with_rows_has_one_block_of_the_three_files_hashed_as_placed(april_project, refused,
                                                                                      monkeypatch, capsys):
    record = monitor(monkeypatch, april_project, capsys)
    html, _, err = dashboard(monkeypatch, april_project, capsys)
    assert record["rows"] and err == "" and refused == []
    page = read_page(html)
    assert page.tags.count("script") == 1 and page.tags.count("style") == 1
    (block,), (style,) = page.scripts, page.styles
    assert block == "\n".join(lf(path) for path in (PAGE_SCRIPT, CHART_SCRIPT, MOVED_SCRIPT))
    assert_builds_no_markup(block)
    (policy,) = [attributes["content"] for tag, attributes in page.head
                 if tag == "meta" and attributes.get("http-equiv") == "Content-Security-Policy"]
    assert policy == POLICY.format(script=sha256_name(block), style=sha256_name(style))
    names = TOP_LEVEL.findall(block)
    assert len(names) == len(set(names)), "no top-level name is declared twice in the block"
    assert block.count("style.") == 2
