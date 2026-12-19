"""The small line in each card, its caption and the notes that stand in for it (chart-output T-002), and the
Trend pop-up with the full chart, the table of points and the trend's query (T-003).

E2E-103, TC-121 to TC-127, TC-SEC-12, TC-SEC-13a; E2E-104, TC-131 to TC-135, TC-SEC-13b, TC-SEC-18. Expected numbers come from a direct run_metric call
(tests.dashboard_support.direct); expected words and dates are written by hand from the spec and design.
"""

import json
import math
import re
from datetime import date
from decimal import Decimal

import pytest

import harness.dashboard_dialogs
import harness.dashboard_page
from harness.dashboard import Dashboard, TileResult
from harness.dashboard_charts import SMALL, chart
from harness.dashboard_page import render_page
from harness.dashboard_periods import Period
from harness.dashboard_tiles import Tile
from harness.dashboard_trends import TOO_LARGE, Trend, TrendPoint, tile_trend
from harness.sql_runner import connect
from tests import test_dashboard_security as security
from tests.dashboard_support import (APRIL_30, HOSTILE, MAY_14, METRICS, PROFILE, REPO, UNSET_KEY, built_page,
                                     dashboard_project, direct, direct_row, read_controls, read_page, run_command)
from tests.dashboard_trend_support import (FEBRUARY_10, JUNE_15, SAMPLE_MONTHS, SAMPLE_RANGE, answering,
                                           monthly_result, read_trend_dialogs, read_trends, recording_trends,
                                           with_class)
from tests.dashboard_trend_support import february_lake, june_lake  # noqa: F401  (fixtures, used by name)

APRIL = Period(date(2026, 4, 1), date(2026, 4, 30), "last complete month", "April 2026", "month",
               date(2026, 3, 1), date(2026, 3, 31), "March 2026")
STYLES = (REPO / "harness" / "dashboard_page.css").read_text(encoding="utf-8")
TOO_SHORT_WORDS = "Not enough complete months for a trend"
FAILED_WORDS = "Trend could not be drawn"
REFUSAL = "No orders have arrived after 2026-04-30; the request starts on 2026-08-01."
WARNING = "No orders have arrived after 2026-04-30; the period to 2026-05-31 is incomplete."
# The allow-list as it stood before this feature (tests/test_dashboard_security.py), written out by hand, and
# the closed set each task of this feature adds to it (SA-2, E-1). T-002 writes one new attribute and no new tag;
# T-003 writes the full chart's grid lines and its printed values and months; T-004 writes each month's marker
# with its label, and makes a chart reachable with the Tab key. Review CR-6 makes the line a point is read on
# a polite live region.
TAGS_BEFORE = {"html", "head", "meta", "title", "style", "script", "body", "main", "h1", "h2", "h3", "p", "strong",
               "code", "div", "section", "span", "button", "dialog", "pre", "table", "thead", "tbody", "tr", "th",
               "td", "ul", "li", "input", "label", "svg", "circle", "path"}
ATTRIBUTES_BEFORE = {"lang", "charset", "http-equiv", "content", "name", "class", "id", "data-status",
                     "aria-labelledby", "hidden", "type", "aria-haspopup", "aria-controls", "role", "disabled",
                     "aria-expanded", "aria-label", "aria-describedby", "aria-hidden", "autocomplete", "checked",
                     "for", "data-definition", "data-lines-on", "data-lines-off", "data-empty", "viewbox", "width",
                     "height", "cx", "cy", "r", "d"}
ADDED_TAGS = {"line", "text", "g"}
ADDED_ATTRIBUTES = {"data-trend", "x", "y", "x1", "x2", "y1", "y2", "data-label", "tabindex", "aria-live"}
REFUSED_TAGS = {"foreignobject", "a", "use", "image", "animate", "set"}
REFUSED_ATTRIBUTES = {"href", "xlink:href", "style", "xmlns"}
NUMBER = r"\d+(?:\.\d+)?"
# A chart's line: move to the first month, then a straight line to each next one, one decimal each.
LINE_PATH = re.compile(r"M\d+\.\d,\d+\.\d(?: L\d+\.\d,\d+\.\d)+")
# The info icon's two strokes, as they were before this feature.
ICON_PATHS = {"M12 16v-4", "M12 8h.01"}


def formatted(value, unit: str) -> str:
    """R-005's formats, written out here from the spec."""
    if unit == "currency":
        return f"{float(value):,.2f}"
    if unit == "percent":
        return f"{float(value):.1f}%"
    return f"{int(value):,}"


def months(count: int, first: date = date(2026, 1, 1)) -> list:
    """The first days of `count` months in a row."""
    start = first.year * 12 + first.month - 1
    return [date(number // 12, number % 12 + 1, 1) for number in range(start, start + count)]


def points(values: list, first: date = date(2026, 1, 1)) -> tuple:
    return tuple(TrendPoint(month, value) for month, value in zip(months(len(values), first), values))


def drawn(values: list, **more) -> Trend:
    return Trend("drawn", points(values, more.pop("first", date(2026, 1, 1))), **more)


def hand_built(trend, title: str = "Hand built", **more) -> str:
    """The page of one hand-built result with this trend."""
    fields = {"status": "ok", "value": 1234.5, "change": 34.5, "percent_change": 2.875, "rank": 1, **more}
    result = TileResult(tile=Tile(key=title, title=title, metric="net_revenue"), period=APRIL, trend=trend, **fields)
    dashboard = Dashboard(as_of=MAY_14, last_arrival=APRIL_30, curated_name="as_of=2026-05-14.duckdb",
                          results=(result,))
    return render_page(dashboard, METRICS, "pydantic_agent")


def only_card(html: str) -> dict:
    (card,) = read_trends(html)
    return card


def small_chart(values: list) -> dict:
    """The small chart of these values, read back as the page reader reads it."""
    svg = chart(points(values), "Hand built", "currency", SMALL)
    card = only_card(f'<section class="card"><div class="trend-area" data-trend="drawn">{svg}</div></section>')
    (read,) = card["charts"]
    return read


def path_places(path: dict) -> list:
    """The (x, y) of each month on one line."""
    assert LINE_PATH.fullmatch(path["d"]), path["d"]
    return [tuple(float(number) for number in place.split(",")) for place in re.findall(r"[\d.]+,[\d.]+", path["d"])]


def circle_place(circle: dict) -> tuple:
    return float(circle["cx"]), float(circle["cy"])


def assert_inside_the_view_box(read: dict) -> None:
    left, top, width, height = (float(number) for number in read["viewbox"].split())
    assert (left, top) == (0.0, 0.0)
    places = [place for path in read["paths"] for place in path_places(path)]
    places += [circle_place(circle) for circle in read["dots"] + read["latest"]]
    assert places
    for x, y in places:
        assert math.isfinite(x) and math.isfinite(y)
        assert 0 < x < width and 0 < y < height, (x, y)


@pytest.fixture
def curated(curated_lake):
    """A read-only connection per as-of date."""
    opened = {}

    def open_for(day: date):
        if day not in opened:
            opened[day] = connect(curated_lake[day])
        return opened[day]

    yield open_for
    for connection in opened.values():
        connection.close()


@pytest.fixture
def project(tmp_path, curated_lake, monkeypatch):
    """A project folder the command runs in, with no key set."""
    folder = (tmp_path / "project").resolve()
    dashboard_project(folder, curated_lake)
    monkeypatch.delenv(UNSET_KEY, raising=False)
    monkeypatch.chdir(folder)
    return folder


def build(monkeypatch, project, as_of: date = MAY_14, tiles_text: str = "") -> str:
    if tiles_text:
        (project / "dashboard.toml").write_text(tiles_text, encoding="utf-8")
    assert run_command(monkeypatch, "dashboard", "--as-of", as_of.isoformat()) == 0
    return built_page(project, as_of).read_text(encoding="utf-8")


# TC-121
@pytest.mark.parametrize("trend, caption", [
    (drawn([1.0, 2.0, 3.0], open_month=date(2026, 4, 1)),
     "By month, Jan to Mar 2026 · April 2026 is still open and is not drawn"),
    (drawn([1.0, 2.0, 3.0, 4.0]), "By month, Jan to Apr 2026"),
    (drawn([float(number) for number in range(12)], first=date(2026, 3, 1)), "By month, Mar 2026 to Feb 2027"),
    (drawn([float(number) for number in range(12)], first=date(2026, 3, 1), open_month=date(2027, 3, 1)),
     "By month, Mar 2026 to Feb 2027 · March 2027 is still open and is not drawn"),
], ids=["april open", "closed", "two years", "two years, march open"])
def test_the_caption_names_the_range_and_the_open_month(trend, caption):
    card = only_card(hand_built(trend))
    assert card["caption"] == [caption]


# TC-122
@pytest.mark.parametrize("as_of", [MAY_14, APRIL_30])
def test_each_chart_is_an_image_named_by_title_points_and_latest_value(monkeypatch, project, curated, as_of):
    html = build(monkeypatch, project, as_of)
    tiles, cards = read_page(html).tiles, read_trends(html)
    assert len(tiles) == len(cards) == 11
    for tile, card in zip(tiles, cards):
        title = tile["title"].strip()
        metric = METRICS[title.lower().replace(" ", "_")]
        answer = direct(curated(as_of), {"metric": metric.name, **SAMPLE_RANGE}, as_of)
        values = [row[answer.columns.index("value")] for row in answer.rows]
        assert len(values) == 4 and None not in values
        assert card["areas"] == ["drawn"], title
        (read,) = card["charts"]
        assert read["role"] == "img" and read["class"].split() == ["chart", "small"]
        assert read["aria-label"] == f"{title} by month, 4 points, latest {formatted(values[-1], metric.unit)}"
        assert len(read["paths"]) == 1 and len(path_places(read["paths"][0])) == 4
        assert len(read["latest"]) == 1 and read["dots"] == []
        # T-004 (D-10): every small chart can be reached with the Tab key.
        assert "aria-hidden" not in read and read["tabindex"] == "0"


# TC-123: four values
def test_four_values_are_one_line_evenly_spaced_with_the_latest_month_marked():
    read = small_chart([1.0, 2.0, 3.0, 4.0])
    assert read["viewbox"] == "0 0 268 56" and read["role"] == "img"
    assert read["aria-label"] == "Hand built by month, 4 points, latest 4.00"
    (path,) = read["paths"]
    places = path_places(path)
    assert len(places) == 4 and read["dots"] == []
    steps = [after[0] - before[0] for before, after in zip(places, places[1:])]
    # Each place is written to one decimal, so two steps may differ by that rounding and no more.
    assert min(steps) > 80 and max(steps) - min(steps) < 0.11, "months are spaced evenly (D-9)"
    assert (places[0][0], places[-1][0]) == (6.0, 262.0), "the line runs from one side's margin to the other's"
    heights = [y for _, y in places]
    assert heights == sorted(heights, reverse=True) and len(set(heights)) == 4, "a larger value is higher up"
    (latest,) = read["latest"]
    assert circle_place(latest) == places[-1]
    # T-004 (D-10, SA-1): after the line and the latest dot, one marker per month: its vertical line and its dot.
    assert read["tags"] == ["path", "circle"] + ["g", "line", "circle"] * 4 and "text" not in read["tags"]
    assert_inside_the_view_box(read)


# TC-123: a gap in the middle
def test_a_gap_breaks_the_line_and_the_month_keeps_its_place():
    whole = path_places(small_chart([1.0, 2.0, 3.0, 4.0, 5.0])["paths"][0])
    read = small_chart([1.0, 2.0, None, 4.0, 5.0])
    first, second = (path_places(path) for path in read["paths"])
    assert first == whole[:2] and second == whole[3:], "the months beside a gap stay where they were"
    assert read["dots"] == [] and circle_place(read["latest"][0]) == whole[4]
    assert read["aria-label"] == "Hand built by month, 4 points, latest 5.00"
    assert_inside_the_view_box(read)


# TC-123: a lone month between gaps
def test_a_lone_month_between_gaps_is_a_dot():
    whole = path_places(small_chart([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0])["paths"][0])
    read = small_chart([1.0, 2.0, None, 4.0, None, 6.0, 7.0])
    assert [path_places(path) for path in read["paths"]] == [whole[:2], whole[5:]]
    (dot,) = read["dots"]
    assert circle_place(dot) == whole[3]
    assert re.fullmatch(NUMBER, dot["r"])
    assert_inside_the_view_box(read)


# TC-123: all equal
@pytest.mark.parametrize("value", [5.0, 0, -3.5])
def test_equal_values_are_a_flat_line_at_mid_height(value):
    read = small_chart([value] * 4)
    (path,) = read["paths"]
    assert {y for _, y in path_places(path)} == {28.0}
    assert circle_place(read["latest"][0])[1] == 28.0


# TC-123: the last month a gap
def test_the_latest_mark_is_on_the_last_month_with_a_value():
    whole = path_places(small_chart([3.0, 1.0, 2.0, 2.5])["paths"][0])
    read = small_chart([3.0, 1.0, 2.0, None])
    (path,) = read["paths"]
    places = path_places(path)
    assert [x for x, _ in places] == [x for x, _ in whole[:3]]
    assert circle_place(read["latest"][0]) == places[-1]
    assert read["aria-label"] == "Hand built by month, 3 points, latest 2.00"
    assert_inside_the_view_box(read)


# TC-123: a lone latest month, and values that are not floats
def test_a_lone_latest_month_and_exact_values_are_drawn():
    from decimal import Decimal

    read = small_chart([Decimal("10.5"), 12, None, Decimal("11.25")])
    assert len(read["paths"]) == 1 and len(read["dots"]) == 1
    assert circle_place(read["latest"][0]) == circle_place(read["dots"][0])
    assert read["aria-label"] == "Hand built by month, 3 points, latest 11.25"
    assert_inside_the_view_box(read)


TREND_STATES = [
    ("drawn", drawn([1.0, 2.0, 3.0, 4.0], open_month=date(2026, 5, 1))),
    ("drawn with a warning", drawn([1.0, 2.0, 3.0, 4.0], message=WARNING)),
    ("too short", Trend("too_short", open_month=date(2026, 5, 1))),
    ("refused", Trend("failed", message=REFUSAL)),
    ("error", Trend("failed", message="RuntimeError")),
]


# TC-124: the five states of the line area
def test_the_line_area_shows_its_state_in_words():
    read = {name: only_card(hand_built(trend)) for name, trend in TREND_STATES}
    for name in ("drawn", "drawn with a warning"):
        card = read[name]
        assert card["areas"] == ["drawn"] and len(card["charts"]) == 1 and card["trend-note"] == []
        assert card["charts"][0]["aria-label"] == "Hand built by month, 4 points, latest 4.00"
    assert read["drawn"]["trend-warning"] == []
    assert read["drawn"]["caption"] == ["By month, Jan to Apr 2026 · May 2026 is still open and is not drawn"]
    assert read["drawn with a warning"]["trend-warning"] == [WARNING]
    assert read["drawn with a warning"]["caption"] == ["By month, Jan to Apr 2026"]
    # D-3: the warning sits under the line and its caption.
    order = [attributes.get("class") for tag, attributes in read["drawn with a warning"]["inside"] if tag != "path"
             and tag != "circle"]
    # T-004: the four months' markers are inside the chart, and the line a point is read on is right under it.
    assert order == ["chart small", *["marker", "cross"] * 4, "reading", "caption", "trend-warning"]
    short = read["too short"]
    assert short["areas"] == ["too_short"] and short["trend-note"] == [TOO_SHORT_WORDS]
    assert short["text"].strip() == TOO_SHORT_WORDS and short["charts"] == [] and short["caption"] == []
    for name, reason in (("refused", REFUSAL), ("error", "RuntimeError")):
        failed = read[name]
        assert failed["areas"] == ["failed"] and failed["charts"] == [] and failed["caption"] == []
        assert failed["trend-note"] == [f"{FAILED_WORDS} {reason}"]
        assert ("strong", {}) in failed["inside"]
    assert f'<p class="trend-note"><strong>{FAILED_WORDS}</strong> RuntimeError</p>' in hand_built(TREND_STATES[4][1])


# TC-124: no trend, no line area
@pytest.mark.parametrize("more", [{"status": "refused", "value": None, "change": None, "percent_change": None,
                                   "rank": None, "message": "No orders have arrived"}, {}],
                         ids=["no number", "a number"])
def test_a_result_with_no_trend_has_no_line_area(more):
    html = hand_built(None, **more)
    card = only_card(html)
    assert card["areas"] == [] and card["charts"] == [] and card["text"] == ""
    assert "trend" not in html.split("</head>")[1]
    assert [tag for tag, _ in read_page(html).elements].count("svg") == 1, "the info icon only"


# TC-124, R-008: the tile's own texts are what they were
@pytest.mark.parametrize("name, trend", TREND_STATES, ids=[name for name, _ in TREND_STATES])
@pytest.mark.parametrize("more", [{}, {"status": "incomplete", "message": WARNING},
                                  {"change": None, "percent_change": None, "rank": None}],
                         ids=["ok", "incomplete", "no comparison"])
def test_a_trend_changes_no_text_of_the_tile(name, trend, more):
    with_trend, without = read_page(hand_built(trend, **more)), read_page(hand_built(None, **more))
    assert with_trend.tiles == without.tiles
    (tile,) = with_trend.tiles
    assert tile["value"] == "1,234.50" and tile["asof"] == "As of 2026-05-14"
    assert tile["period"] == "April 2026 (last complete month)"
    for part in ("change", "versus", "note"):
        assert tile.get(part) == without.tiles[0].get(part)
    assert with_trend.texts["t1-title"] == "Hand built"
    # No class of the tile's reader is used inside the line area (P-8).
    for _, attributes in only_card(hand_built(trend, **more))["inside"]:
        assert not set((attributes.get("class") or "").split()) & {"title", "rank", "value", "change", "versus",
                                                                  "period", "note", "asof"}


# TC-125
def test_a_switched_off_tile_holds_its_line(monkeypatch, project):
    html = build(monkeypatch, project, MAY_14, '[[tile]]\nmetric = "gross_revenue"\nenabled = false\n')
    (hidden,) = [card for card in read_trends(html) if card["hidden"]]
    (tile,) = [tile for tile in read_page(html).tiles if tile["hidden"]]
    assert tile["title"] == "Gross revenue" and tile["id"] == hidden["id"]
    assert hidden["areas"] == ["drawn"] and len(hidden["charts"]) == 1
    assert hidden["charts"][0]["aria-label"].startswith("Gross revenue by month, 4 points, latest ")
    assert hidden["caption"] == ["By month, Jan to Apr 2026 · May 2026 is still open and is not drawn"]


# TC-126
def test_the_page_module_still_offers_the_one_format_function():
    assert harness.dashboard_page.format_value is harness.dashboard_dialogs.format_value
    assert harness.dashboard_dialogs.format_value.__module__ == "harness.dashboard_dialogs"
    assert harness.dashboard_page.format_value(1234567.891, "currency") == "1,234,567.89"


# TC-127
def test_the_styles_hold_the_charts_colours_and_keep_a_chart_inside_its_card():
    lowered = STYLES.lower()
    assert "#1a8062" in lowered and "#e3e9e4" in lowered
    for name in (".trend-area", ".chart", ".line", ".dot", ".latest", ".caption", ".trend-warning", ".trend-note"):
        assert re.search(re.escape(name) + r"\b", STYLES), name
    (rule,) = re.findall(r"svg\.chart \{([^}]*)\}", STYLES)
    assert "max-width: 100%" in rule and "height: auto" in rule, "a chart never makes its card scroll sideways"
    assert "url(" not in lowered and "@import" not in lowered


# TC-SEC-12
def test_the_allow_list_gains_only_what_this_feature_writes():
    assert security.ALLOWED_TAGS == TAGS_BEFORE | ADDED_TAGS
    assert security.ALLOWED_ATTRIBUTES == ATTRIBUTES_BEFORE | ADDED_ATTRIBUTES
    assert not security.ALLOWED_TAGS & REFUSED_TAGS and not security.ALLOWED_ATTRIBUTES & REFUSED_ATTRIBUTES


# TC-SEC-12
def test_the_charts_hold_numbers_and_fixed_words_only(monkeypatch, project):
    entries = ('[[tile]]\nmetric = "unit_sold"\n[[tile]]\nmetric = "gross_revenue"\nenabled = false\n'
               '[[tile]]\nmetric = "net_revenue"\ntitle = "Net revenue, EMEA"\nwhere = { region = "EMEA" }\n')
    html = build(monkeypatch, project, MAY_14, entries)
    security.assert_only_the_templates_markup(html)
    page = read_page(html)
    assert not set(page.tags) & REFUSED_TAGS and not page.attribute_names & REFUSED_ATTRIBUTES
    assert html.lower().count("<title") == 1
    # T-003: a drawn trend is drawn a second time in its Trend pop-up; the small ones are still one per card.
    charts = [attributes for tag, attributes in page.elements
              if tag == "svg" and "small" in (attributes.get("class") or "").split()]
    assert len(charts) == 12
    for tag, attributes in page.elements:
        for name in ("cx", "cy", "r", "x", "y", "x1", "x2", "y1", "y2", "width", "height"):
            if name in attributes:
                assert re.fullmatch(NUMBER, attributes[name]), (tag, attributes)
        if "d" in attributes:
            assert LINE_PATH.fullmatch(attributes["d"]) or attributes["d"] in ICON_PATHS, attributes
        if "viewbox" in attributes:
            assert attributes["viewbox"] in ("0 0 268 56", "0 0 680 260", "0 0 24 24"), attributes
        if "class" in attributes:
            assert re.fullmatch(r"[a-z-]+(?: [a-z-]+)*", attributes["class"]), attributes
        if "data-trend" in attributes:
            assert attributes["data-trend"] in ("drawn", "too_short", "failed"), attributes
        if "id" in attributes:
            assert attributes["id"] in security.FIXED_IDS or re.fullmatch(r"t\d+(-[a-z-]+)?", attributes["id"])
    for card in read_trends(html):
        for tag, attributes in card["inside"]:
            assert tag in ("svg", "path", "circle", "p", "strong", "g", "line"), tag
            assert set(attributes) <= {"class", "role", "aria-label", "viewbox", "d", "cx", "cy", "r", "tabindex",
                                       "data-label", "x1", "x2", "y1", "y2", "aria-live"}, attributes
            assert set((attributes.get("class") or "").split()) <= {
                "chart", "small", "line", "dot", "latest", "caption", "trend-warning", "trend-note", "marker",
                "cross", "point", "reading"}, attributes
    # T-003: the Trend pop-up is the same closed set, with the full chart's lines and printed words.
    popups = read_trend_dialogs(html)
    assert len(popups) == 12
    for popup in popups.values():
        for tag, attributes in popup["elements"]:
            assert tag in POPUP_TAGS, tag
            assert set(attributes) <= POPUP_ATTRIBUTES, attributes
            assert set((attributes.get("class") or "").split()) <= POPUP_CLASSES, attributes


# TC-SEC-13a: a title, on a built page
def test_a_hostile_title_is_the_charts_name_as_text(monkeypatch, project, curated):
    entries = "".join(f'[[tile]]\nmetric = "net_revenue"\ntitle = {security.toml_string(title)}\n'
                      for title in HOSTILE)
    html = build(monkeypatch, project, MAY_14, entries)
    security.assert_only_the_templates_markup(html)
    answer = direct(curated(MAY_14), {"metric": "net_revenue", **SAMPLE_RANGE}, MAY_14)
    latest = formatted(answer.rows[-1][answer.columns.index("value")], "currency")
    tiles, cards = read_page(html).tiles, read_trends(html)
    names = {tile["title"]: card["charts"][0]["aria-label"] for tile, card in zip(tiles, cards)}
    for title in HOSTILE:
        assert names[title] == f"{title} by month, 4 points, latest {latest}"


# TC-SEC-13a: a warning, a refusal and an error kind, on a drawn and a failed trend
@pytest.mark.parametrize("hostile", HOSTILE)
def test_hostile_trend_words_are_shown_as_text(hostile):
    html = hand_built(drawn([1.0, 2.0, 3.0, 4.0], message=hostile), title=hostile)
    security.assert_only_the_templates_markup(html)
    card = only_card(html)
    assert card["trend-warning"] == [hostile]
    assert card["charts"][0]["aria-label"] == f"{hostile} by month, 4 points, latest 4.00"
    # The chart, its line and latest dot, the caption and the warning; T-004 adds four markers of three
    # elements each and the reading line. Hostile words add no element.
    assert card["areas"] == ["drawn"] and len(card["inside"]) == 5 + 4 * 3 + 1
    html = hand_built(Trend("failed", message=hostile), title=hostile)
    security.assert_only_the_templates_markup(html)
    card = only_card(html)
    assert card["trend-note"] == [f"{FAILED_WORDS} {hostile}"]
    assert [tag for tag, _ in card["inside"]] == ["p", "strong"] and card["areas"] == ["failed"]
    assert read_page(html).tiles[0]["title"] == hostile


# E2E-103
def test_a_page_with_one_complete_month_shows_every_number_and_no_line(monkeypatch, tmp_path, curated_lake,
                                                                        february_lake, capsys):  # noqa: F811
    project = (tmp_path / "project").resolve()
    dashboard_project(project, curated_lake)
    (project / "harness.toml").write_text(f'{PROFILE}[lake]\nroot = "{february_lake.parent.parent}"\n')
    monkeypatch.delenv(UNSET_KEY, raising=False)
    monkeypatch.chdir(project)
    assert run_command(monkeypatch, "dashboard", "--as-of", "2026-02-10") == 0
    printed = capsys.readouterr()
    assert printed.out.splitlines() == [str(built_page(project, FEBRUARY_10))] and printed.err == ""
    html = built_page(project, FEBRUARY_10).read_text(encoding="utf-8")
    tiles, cards = read_page(html).tiles, read_trends(html)
    assert len(tiles) == len(cards) == 11
    con = connect(february_lake)
    try:
        for tile, card in zip(tiles, cards):
            metric = METRICS[tile["title"].strip().lower().replace(" ", "_")]
            row = direct_row(con, {"metric": metric.name, "from": "2026-01-01", "to": "2026-01-31"}, FEBRUARY_10)
            assert tile["value"].strip() == formatted(row["value"], metric.unit)
            assert card["areas"] == ["too_short"] and card["trend-note"] == [TOO_SHORT_WORDS]
            assert card["charts"] == [] and card["caption"] == []
    finally:
        con.close()
    assert [attributes for tag, attributes in read_page(html).elements
            if tag == "svg" and "chart" in (attributes.get("class") or "").split()] == []
    assert not [button for button in read_controls(html).buttons if "trend" in button.get("class", "").split()]


# ---- T-003: the Trend pop-up ----

SCALE_WORDS = "The scale fits the data and does not start at zero."
EMEA = '[[tile]]\nmetric = "net_revenue"\ntitle = "Net revenue, EMEA"\nwhere = { region = "EMEA" }\n'
GROSS_OFF = '[[tile]]\nmetric = "gross_revenue"\nenabled = false\n'
SAMPLE_LABELS = ["Jan 2026", "Feb 2026", "Mar 2026", "Apr 2026"]
# Everything a Trend pop-up may hold (SA-2, the page contract): a tag, attribute or class outside these is a defect.
POPUP_TAGS = {"h2", "h3", "svg", "line", "text", "path", "circle", "p", "table", "thead", "tbody", "tr", "th", "td",
              "div", "pre", "span", "button", "g"}
POPUP_ATTRIBUTES = {"class", "id", "role", "aria-label", "viewbox", "d", "cx", "cy", "r", "x", "y", "x1", "x2", "y1",
                    "y2", "type", "tabindex", "data-label", "aria-live"}
POPUP_CLASSES = {"chart", "full", "grid", "tick", "month", "line", "dot", "latest", "scale", "trend-warning",
                 "points", "queries", "sql", "params", "source", "request", "status", "actions", "copy", "close",
                 "marker", "cross", "point", "reading"}


def middle_text(low, high, unit: str) -> str:
    """The middle of the scale in R-005's format; it is half-way between two of the data's own values (D-9)."""
    middle = (float(low) + float(high)) / 2
    if unit == "currency":
        return f"{middle:,.2f}"
    if unit == "percent":
        return f"{middle:.1f}%"
    return f"{middle:,.0f}"


def trend_buttons(html: str) -> list:
    return [button for button in read_controls(html).buttons if "trend" in button.get("class", "").split()]


def only_popup(html: str) -> dict:
    (popup,) = read_trend_dialogs(html).values()
    return popup


def full_chart(popup: dict) -> dict:
    """The pop-up's one chart: its attributes and the attributes of its grid lines, paths and circles."""
    (svg,) = [attributes for tag, attributes in popup["elements"] if tag == "svg"]
    assert svg["class"].split() == ["chart", "full"] and svg["role"] == "img" and svg["viewbox"] == "0 0 680 260"
    elements = popup["elements"]
    return {**svg, "grid": with_class(elements, "grid"), "ticks": with_class(elements, "tick"),
            "months": with_class(elements, "month"), "paths": with_class(elements, "line"),
            "dots": with_class(elements, "dot"), "latest": with_class(elements, "latest")}


def metric_of(title: str):
    return METRICS[{"Net revenue, EMEA": "net_revenue"}.get(title, title.lower().replace(" ", "_"))]


# TC-131: the built page
def test_a_drawn_card_has_one_trend_button_for_its_own_dialog(monkeypatch, project):
    html = build(monkeypatch, project, MAY_14, GROSS_OFF)
    page, popups, buttons = read_page(html), read_trend_dialogs(html), trend_buttons(html)
    assert len(page.tiles) == 11 and [tile["hidden"] for tile in page.tiles].count(True) == 1
    wanted = [f"{tile['id']}-trend" for tile in page.tiles]
    assert [button["aria-controls"] for button in buttons] == wanted
    for button in buttons:
        assert button["aria-haspopup"] == "dialog" and button["type"] == "button" and button["text"] == "Trend"
    # D-13: the dialog of the switched-off tile is in the page too.
    assert list(popups) == wanted
    headings = {attributes["id"] for tag, attributes in page.elements if tag == "h2" and "id" in attributes}
    for dialog_id, popup in popups.items():
        assert popup["labelledby"] == f"{dialog_id}-title" and popup["labelledby"] in headings
        assert len(popup["copy"]) == 1 and len(popup["close"]) == 1
    # Each button sits in its own card, and the Trend pop-ups come after every Query pop-up.
    cards = html.split('<section class="card"')[1:]
    assert len(cards) == 11
    for tile, card in zip(page.tiles, cards):
        inside = card.split("</section>")[0]
        assert inside.count('class="trend"') == 1 and f'aria-controls="{tile["id"]}-trend"' in inside
    assert html.index('<dialog id="t1-trend"') > html.rindex('-query" aria-labelledby')
    ids = [attributes["id"] for _, attributes in page.elements if "id" in attributes]
    assert len(ids) == len(set(ids))


# TC-131: no line, no button and no dialog
@pytest.mark.parametrize("trend", [Trend("too_short"), Trend("failed", message=REFUSAL),
                                   Trend("failed", message="RuntimeError"), None],
                         ids=["too short", "refused", "error", "no trend"])
def test_a_card_without_a_line_has_no_trend_button_and_no_trend_dialog(trend):
    html = hand_built(trend)
    assert trend_buttons(html) == [] and read_trend_dialogs(html) == {}
    assert [attributes.get("id") for tag, attributes in read_page(html).elements if tag == "dialog"] == ["t1-query"]
    assert len(trend_buttons(hand_built(drawn([1.0, 2.0])))) == 1


# TC-132
@pytest.mark.parametrize("as_of", [MAY_14, APRIL_30])
def test_the_trend_pop_up_shows_every_point_and_the_scales_three_values(monkeypatch, project, curated, as_of):
    html = build(monkeypatch, project, as_of, EMEA)
    tiles, popups = read_page(html).tiles, read_trend_dialogs(html)
    assert len(tiles) == len(popups) == 12
    for tile in tiles:
        title, popup = tile["title"].strip(), popups[f"{tile['id']}-trend"]
        metric = metric_of(title)
        request = {"metric": metric.name, **SAMPLE_RANGE}
        if title == "Net revenue, EMEA":
            request["where"] = {"region": "EMEA"}
        answer = direct(curated(as_of), request, as_of)
        values = [row[answer.columns.index("value")] for row in answer.rows]
        assert len(values) == 4 and None not in values
        assert popup["heading"] == f"{title} by month · as of {as_of.isoformat()}"
        (table,) = popup["tables"]
        assert table["columns"] == ["Month", "Value"]
        assert table["rows"] == [[label, formatted(value, metric.unit)] for label, value in zip(SAMPLE_LABELS, values)]
        low, high = min(values), max(values)
        assert low != high, title
        assert popup["tick"] == [formatted(low, metric.unit), middle_text(low, high, metric.unit),
                                 formatted(high, metric.unit)], title
        assert popup["month"] == ["Jan 2026", "Feb", "Mar", "Apr"]
        assert popup["scale"] == [SCALE_WORDS] and popup["trend-warning"] == []
        read = full_chart(popup)
        assert read["aria-label"] == f"{title} by month, 4 points, latest {formatted(values[-1], metric.unit)}"
        assert_the_full_charts_geometry(read, values)


def assert_the_full_charts_geometry(read: dict, values: list) -> None:
    """The line, its grid and its printed words sit where the values put them, inside the view box."""
    (path,) = read["paths"]
    places = path_places(path)
    assert len(places) == len(values) and len(read["latest"]) == 1 and read["dots"] == []
    assert circle_place(read["latest"][0]) == places[-1]
    for x, y in places:
        assert 0 < x < 680 and 0 < y < 260
    # A larger value is higher up; the months run left to right, evenly.
    by_height = sorted(range(len(values)), key=lambda index: places[index][1])
    assert by_height == sorted(range(len(values)), key=lambda index: -float(values[index]))
    steps = [after[0] - before[0] for before, after in zip(places, places[1:])]
    assert min(steps) > 100 and max(steps) - min(steps) < 0.11
    # Three level lines, lowest value first: the lowest and highest pass through the lowest and highest point.
    heights = [float(line["y1"]) for line in read["grid"]]
    assert len(heights) == 3 and all(line["y1"] == line["y2"] for line in read["grid"])
    assert heights[0] == max(y for _, y in places) and heights[2] == min(y for _, y in places)
    assert heights[0] > heights[1] > heights[2] and abs(heights[1] - (heights[0] + heights[2]) / 2) < 0.11
    for line in read["grid"]:
        assert float(line["x1"]) == places[0][0] and float(line["x2"]) == places[-1][0]
    # Each printed value is left of the line's first month; each month's name is under its own month.
    assert all(0 < float(tick["x"]) < places[0][0] and 0 < float(tick["y"]) < 260 for tick in read["ticks"])
    assert [float(month["x"]) for month in read["months"]] == [x for x, _ in places]
    assert all(max(y for _, y in places) < float(month["y"]) < 260 for month in read["months"])


# TC-133
def test_a_gap_reads_no_rows_and_the_warning_is_in_the_pop_up():
    popup = only_popup(hand_built(drawn([1.0, None, 3.0, 4.5], message=WARNING)))
    (table,) = popup["tables"]
    assert table["columns"] == ["Month", "Value"]
    assert table["rows"] == [["Jan 2026", "1.00"], ["Feb 2026", "No rows"], ["Mar 2026", "3.00"], ["Apr 2026", "4.50"]]
    assert popup["trend-warning"] == [WARNING]
    assert popup["heading"] == "Hand built by month · as of 2026-05-14"
    assert popup["tick"] == ["1.00", "2.75", "4.50"] and popup["month"] == ["Jan 2026", "Feb", "Mar", "Apr"]
    read = full_chart(popup)
    # D-5: the gap breaks the line; the lone month before it is a dot.
    assert len(read["paths"]) == 1 and len(read["dots"]) == 1 and len(read["latest"]) == 1
    assert read["aria-label"] == "Hand built by month, 3 points, latest 4.50"
    # The warning sits between the line about the scale and the table.
    order = [attributes.get("class") for tag, attributes in popup["elements"] if tag in ("svg", "p", "table")]
    # T-004: the line a point is read on is right under the chart.
    assert order[:5] == ["chart full", "reading", "scale", "trend-warning", "points"]


# TC-133, D-9: equal values, and a range over two years
def test_equal_values_print_one_level_and_a_new_year_is_named():
    popup = only_popup(hand_built(drawn([7.0] * 12, first=date(2026, 3, 1))))
    assert popup["tick"] == ["7.00"]
    read = full_chart(popup)
    assert len(read["grid"]) == 1 and {y for _, y in path_places(read["paths"][0])} == {float(read["grid"][0]["y1"])}
    assert popup["month"] == ["Mar 2026", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec", "Jan 2027",
                              "Feb"]
    (table,) = popup["tables"]
    assert [row[0] for row in table["rows"]][::11] == ["Mar 2026", "Feb 2027"] and len(table["rows"]) == 12


# TC-134
def test_the_trend_pop_up_shows_the_trends_own_query(monkeypatch, project, curated, curated_lake):
    html = build(monkeypatch, project, MAY_14, EMEA + GROSS_OFF)
    tiles, popups = read_page(html).tiles, read_trend_dialogs(html)
    assert len(tiles) == len(popups) == 12
    for tile in tiles:
        title, popup = tile["title"].strip(), popups[f"{tile['id']}-trend"]
        request = {"metric": metric_of(title).name, **SAMPLE_RANGE}
        if title == "Net revenue, EMEA":
            request["where"] = {"region": "EMEA"}
        answer = direct(curated(MAY_14), request, MAY_14)
        assert popup["sql"] == [answer.sql] and "month" in answer.sql.lower()
        assert popup["params"][0].startswith("Parameters: ") and len(popup["params"]) == 1
        shown = json.loads(popup["params"][0].removeprefix("Parameters: "))
        assert shown == json.loads(json.dumps(answer.params, default=str)) and shown
        # D-24: the curated file's name only.
        assert popup["source"] == [curated_lake[MAY_14].name] and "/" not in popup["source"][0]
        assert json.loads(popup["request"][0]) == request
        (copy,), (close,) = popup["copy"], popup["close"]
        assert "disabled" not in copy and copy["type"] == close["type"] == "button"
        # The table of points is the pop-up's only table: the query's rows are the points already shown.
        assert len(popup["tables"]) == 1 and popup["which"] == [] and popup["none"] == []
    emea = popups[[f"{tile['id']}-trend" for tile in tiles if tile["title"].strip() == "Net revenue, EMEA"][0]]
    assert "EMEA" in emea["params"][0]


# TC-135
def test_the_click_handler_opens_a_trend_buttons_dialog():
    script = (REPO / "harness" / "dashboard_page.js").read_text(encoding="utf-8")
    assert re.search(r'const trend = pressed\(event, "trend"\);\s*if \(trend\) \{\s*openDialog\(trend\);\s*return;', script)
    assert script.count("function openDialog(") == 1 and script.count("showModal") == 1
    assert len(script.splitlines()) <= 300


# TC-SEC-13b: a title, on a built page
def test_a_hostile_title_is_the_trend_pop_ups_heading_as_text(monkeypatch, project):
    entries = "".join(f'[[tile]]\nmetric = "net_revenue"\ntitle = {security.toml_string(title)}\n'
                      for title in HOSTILE)
    html = build(monkeypatch, project, MAY_14, entries)
    security.assert_only_the_templates_markup(html)
    tiles, popups = read_page(html).tiles, read_trend_dialogs(html)
    assert len(popups) == 11 + len(HOSTILE)
    headings = {tile["title"]: popups[f"{tile['id']}-trend"] for tile in tiles}
    for title in HOSTILE:
        popup = headings[title]
        assert popup["heading"] == f"{title} by month · as of 2026-05-14"
        assert full_chart(popup)["aria-label"].startswith(f"{title} by month, 4 points, latest ")
        assert {tag for tag, _ in popup["elements"]} <= POPUP_TAGS


# TC-SEC-13b: a warning, through the pop-up
@pytest.mark.parametrize("hostile", HOSTILE)
def test_hostile_trend_words_are_text_in_the_pop_up(hostile):
    html = hand_built(drawn([1.0, 2.0, 3.0, 4.0], message=hostile), title=hostile)
    security.assert_only_the_templates_markup(html)
    popup = only_popup(html)
    assert popup["heading"] == f"{hostile} by month · as of 2026-05-14"
    assert popup["trend-warning"] == [hostile]
    assert full_chart(popup)["aria-label"] == f"{hostile} by month, 4 points, latest 4.00"
    assert {tag for tag, _ in popup["elements"]} <= POPUP_TAGS
    assert len(popup["elements"]) == len(only_popup(hand_built(drawn([1.0, 2.0, 3.0, 4.0], message="x")))["elements"])


# TC-SEC-18
def test_every_trend_pop_up_holds_one_queries_element_and_one_status_line(monkeypatch, project):
    html = build(monkeypatch, project, MAY_14, EMEA + GROSS_OFF)
    popups = read_trend_dialogs(html)
    assert len(popups) == 12
    for popup in popups.values():
        elements = popup["elements"]
        assert len(with_class(elements, "queries")) == 1
        (status,) = with_class(elements, "status")
        assert status == {"class": "status", "role": "status"} and popup["status"] == [""]
        assert [attributes for _, attributes in elements if attributes.get("role") == "status"] == [status]
        # The line a point is read on (T-004) is never the status line the copy code writes to.
        assert not [attributes for attributes in with_class(elements, "reading")
                    if "status" in attributes["class"].split()]
        (queries,) = [index for index, (_, attributes) in enumerate(elements)
                      if "queries" in (attributes.get("class") or "").split()]
        assert [attributes.get("class") for _, attributes in elements[queries + 1:queries + 3]] == ["sql", "params"]


# E2E-104
def test_a_month_that_ended_with_no_rows_is_a_gap_with_the_warning(monkeypatch, tmp_path, curated_lake, june_lake,  # noqa: F811
                                                                   capsys):
    project = (tmp_path / "project").resolve()
    dashboard_project(project, curated_lake,
                      '[[tile]]\nmetric = "average_order_value"\nperiod = "last_complete_quarter"\n')
    (project / "harness.toml").write_text(f'{PROFILE}[lake]\nroot = "{june_lake.parent.parent}"\n')
    monkeypatch.delenv(UNSET_KEY, raising=False)
    monkeypatch.chdir(project)
    assert run_command(monkeypatch, "dashboard", "--as-of", "2026-06-15") == 0
    printed = capsys.readouterr()
    assert printed.out.splitlines()[0] == str(built_page(project, JUNE_15))
    assert "trend" not in printed.out and printed.err == ""
    html = built_page(project, JUNE_15).read_text(encoding="utf-8")
    tiles, cards, popups = read_page(html).tiles, read_trends(html), read_trend_dialogs(html)
    assert len(tiles) == len(cards) == 11
    ((quarter, card),) = [(tile, card) for tile, card in zip(tiles, cards) if tile["title"] == "Average order value"]
    con = connect(june_lake)
    try:
        answer = direct(con, {"metric": "average_order_value", "from": "2026-01-01", "to": "2026-05-31",
                              "every": "month"}, JUNE_15)
    finally:
        con.close()
    values = [row[answer.columns.index("value")] for row in answer.rows]
    assert len(values) == 4 and answer.warnings[0] == WARNING
    # D-3: the line is drawn, with the metric layer's warning under it.
    assert card["areas"] == ["drawn"] and card["trend-warning"] == [WARNING]
    assert card["charts"][0]["aria-label"] == f"Average order value by month, 4 points, latest {formatted(values[-1], 'currency')}"
    assert list(popups) == [f"{quarter['id']}-trend"] and len(trend_buttons(html)) == 1
    popup = popups[f"{quarter['id']}-trend"]
    (table,) = popup["tables"]
    assert table["rows"] == [*([label, formatted(value, "currency")] for label, value in zip(SAMPLE_LABELS, values)),
                             ["May 2026", "No rows"]]
    assert popup["trend-warning"] == [WARNING] and popup["heading"] == "Average order value by month · as of 2026-06-15"
    assert popup["month"] == ["Jan 2026", "Feb", "Mar", "Apr", "May"]
    # R-007: the automatic tiles are refused, have no number and no line area at all.
    for tile, other in zip(tiles, cards):
        if tile is not quarter:
            assert tile["status"] == "refused" and "value" not in tile and other["areas"] == [] and other["text"] == ""


# Review CR-2: the largest values the trend lets through are drawn and printed
@pytest.mark.parametrize("largest", [float(TOO_LARGE - 1), TOO_LARGE - 1, Decimal(TOO_LARGE - 1)])
def test_values_just_inside_the_limit_are_drawn_inside_the_view_box(largest):
    amounts = [largest, -largest, 1, 2]
    run, _ = answering(monthly_result(list(zip(SAMPLE_MONTHS, amounts))))
    trend = tile_trend(run, Tile(key="k", title="Hand built", metric="net_revenue"), MAY_14)
    assert trend.status == "drawn"
    html = hand_built(trend)
    (read,) = only_card(html)["charts"]
    assert_inside_the_view_box(read)
    popup = only_popup(html)
    assert popup["tick"] == [formatted(-largest, "currency"), "0.00", formatted(largest, "currency")]
    (table,) = popup["tables"]
    assert [row[1] for row in table["rows"]] == [formatted(amount, "currency") for amount in amounts]


# Review CR-3: the pop-up prints the request the trend recorded, and works none out
def test_the_trend_pop_up_prints_the_request_the_trend_carries():
    recorded = {"metric": "net_revenue", "from": "2026-01-01", "to": "2026-02-28", "every": "month",
                "where": {"region": "EMEA"}, "marker": "only the recorded request has this"}
    popup = only_popup(hand_built(drawn([1.0, 2.0], request=recorded)))
    assert popup["request"] == [json.dumps(recorded, indent=2)]
    # A trend handed in without a request has none to show, as one without a query has none to copy.
    assert only_popup(hand_built(drawn([1.0, 2.0])))["request"] == [""]


# Review CR-3: on a built page the words are, character for character, the request that ran
def test_the_request_words_of_a_built_trend_pop_up_are_the_request_sent(monkeypatch, project):
    calls = recording_trends(monkeypatch)
    html = build(monkeypatch, project, MAY_14, EMEA)
    popups = read_trend_dialogs(html)
    assert len(calls) == len(popups) == 12
    sent = [json.dumps(request, indent=2) for _, request, *_ in calls]
    assert sorted(popup["request"][0] for popup in popups.values()) == sorted(sent)
    for tile in read_page(html).tiles:
        title = tile["title"].strip()
        request = {"metric": metric_of(title).name, **SAMPLE_RANGE}
        if title == "Net revenue, EMEA":
            request["where"] = {"region": "EMEA"}
        assert popups[f"{tile['id']}-trend"]["request"] == [json.dumps(request, indent=2)]


# Review CR-4: values so close that their printed levels would be the same words
def test_a_level_whose_printed_value_repeats_is_printed_once(curated):
    # The metric layer's own April refund rate, moved to the middle of its printed step so close values share it.
    april = direct(curated(MAY_14), {"metric": "refund_rate", **SAMPLE_RANGE}, MAY_14).rows[-1][1]
    middle = round(float(april), 1)
    values = [middle - 0.02, middle - 0.01, middle + 0.01, middle + 0.02]
    label = formatted(april, "percent")
    assert {formatted(value, "percent") for value in values} == {label}
    result = TileResult(tile=Tile(key="r", title="Refund rate", metric="refund_rate"), period=APRIL, status="ok",
                        value=values[-1], trend=drawn(values))
    dashboard = Dashboard(as_of=MAY_14, last_arrival=APRIL_30, curated_name="as_of=2026-05-14.duckdb",
                          results=(result,))
    popup = only_popup(render_page(dashboard, METRICS, "pydantic_agent"))
    assert popup["tick"] == [label]
    read = full_chart(popup)
    # The three level lines stay; only the repeated words go.
    assert len(read["grid"]) == 3 and len({line["y1"] for line in read["grid"]}) == 3
    assert float(read["ticks"][0]["y"]) - float(read["grid"][0]["y1"]) == 4.0


# Review CR-4: two of three the same, and three different
@pytest.mark.parametrize("values, unit_metric, ticks", [
    ([10, 11, 10, 11], "completed_orders", [formatted(10, "count"), formatted(11, "count")]),
    ([3.2, 4.7, 6.1, 5.0], "refund_rate", [formatted(3.2, "percent"), middle_text(3.2, 6.1, "percent"),
                                           formatted(6.1, "percent")]),
])
def test_only_a_repeated_level_is_dropped(values, unit_metric, ticks):
    result = TileResult(tile=Tile(key="k", title="Hand built", metric=unit_metric), period=APRIL, status="ok",
                        value=values[-1], trend=drawn(values))
    dashboard = Dashboard(as_of=MAY_14, last_arrival=APRIL_30, curated_name="as_of=2026-05-14.duckdb",
                          results=(result,))
    popup = only_popup(render_page(dashboard, METRICS, "pydantic_agent"))
    assert popup["tick"] == ticks and len(ticks) == len(set(ticks))
    assert len(full_chart(popup)["grid"]) == 3


# Review CR-5: at phone width the full chart's printed values and months are large enough to read
def test_at_phone_width_the_full_charts_words_are_readable_and_stay_inside_it():
    from harness.dashboard_charts import FULL, TICK_GAP

    # Desktop is as it was: one rule outside any narrow-screen block sets the 12-unit size.
    assert STYLES.count(".chart .tick, .chart .month { fill: var(--ui-muted); font-size: 12px; }") == 1
    (narrow,) = re.findall(r"@media \(max-width: 480px\) \{\n((?:  \.chart\.full [^\n]*\n)+)\}", STYLES)
    rules = dict(re.findall(r"  ([^{\n]+) \{ ([^}]*) \}\n", narrow))
    assert all(selector.startswith(".chart.full ") for selector in rules), "the card's small chart is not touched"
    (size,) = re.findall(r"font-size: (\d+)px;", rules[".chart.full .tick, .chart.full .month"])
    # A 375 px screen: the pop-up is the screen less 2rem, less its 0.75rem padding and 1 px border on each side,
    # and the chart's 680 units are drawn across what is left.
    drawn_width = 375 - 32 - 24 - 2
    assert int(size) * drawn_width / FULL.width >= 10
    # A value at that size is longer than the room left of the line, so it starts at the chart's left edge
    # instead of ending at the line; the shift must not carry it out of the chart.
    tick = rules[".chart.full .tick"]
    (across, up) = re.findall(r"transform: translate\(-(\d+)px, -(\d+)px\);", tick)[0]
    assert "text-anchor: start;" in tick
    assert 0 <= FULL.side + FULL.left - TICK_GAP - int(across) <= 8
    # It sits above its level line, and the highest one's capitals stay under the chart's top edge.
    assert int(up) >= 8 and FULL.edge + 0.12 / 1.24 * (FULL.height - 2 * FULL.edge - FULL.foot) - int(up) >= int(size)
    # The months between the first and the last would run into each other, so only those two are shown; the
    # last ends at its month, because centred it would pass the chart's right edge.
    assert "display: none;" in rules[".chart.full .month + .month:not(:last-of-type)"]
    assert "text-anchor: end;" in rules[".chart.full .month:last-of-type"]
    assert no_colour_is_new(narrow)


def no_colour_is_new(styles: str) -> bool:
    return not re.search(r"#[0-9a-fA-F]{3,8}\b|rgb\(", styles)
