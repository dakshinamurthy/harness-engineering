"""The small line in each card, its caption and the notes that stand in for it (chart-output T-002).

E2E-103, TC-121 to TC-127, TC-SEC-12, TC-SEC-13a. Expected numbers come from a direct run_metric call
(tests.dashboard_support.direct); expected words and dates are written by hand from the spec and design.
"""

import math
import re
from datetime import date

import pytest

import harness.dashboard_dialogs
import harness.dashboard_page
from harness.dashboard import Dashboard, TileResult
from harness.dashboard_charts import SMALL, chart
from harness.dashboard_page import render_page
from harness.dashboard_periods import Period
from harness.dashboard_tiles import Tile
from harness.dashboard_trends import Trend, TrendPoint
from harness.sql_runner import connect
from tests import test_dashboard_security as security
from tests.dashboard_support import (APRIL_30, HOSTILE, MAY_14, METRICS, PROFILE, REPO, UNSET_KEY, built_page,
                                     dashboard_project, direct, direct_row, read_controls, read_page, run_command)
from tests.dashboard_trend_support import FEBRUARY_10, SAMPLE_RANGE, read_trends
from tests.dashboard_trend_support import february_lake  # noqa: F401  (a fixture, used by name)

APRIL = Period(date(2026, 4, 1), date(2026, 4, 30), "last complete month", "April 2026", "month",
               date(2026, 3, 1), date(2026, 3, 31), "March 2026")
STYLES = (REPO / "harness" / "dashboard_page.css").read_text(encoding="utf-8")
TOO_SHORT_WORDS = "Not enough complete months for a trend"
FAILED_WORDS = "Trend could not be drawn"
REFUSAL = "No orders have arrived after 2026-04-30; the request starts on 2026-08-01."
WARNING = "No orders have arrived after 2026-04-30; the period to 2026-05-31 is incomplete."
# The allow-list as it stood before this feature (tests/test_dashboard_security.py), written out by hand, and
# the closed set each task of this feature adds to it (SA-2, E-1). T-002 writes one new attribute and no new tag.
TAGS_BEFORE = {"html", "head", "meta", "title", "style", "script", "body", "main", "h1", "h2", "h3", "p", "strong",
               "code", "div", "section", "span", "button", "dialog", "pre", "table", "thead", "tbody", "tr", "th",
               "td", "ul", "li", "input", "label", "svg", "circle", "path"}
ATTRIBUTES_BEFORE = {"lang", "charset", "http-equiv", "content", "name", "class", "id", "data-status",
                     "aria-labelledby", "hidden", "type", "aria-haspopup", "aria-controls", "role", "disabled",
                     "aria-expanded", "aria-label", "aria-describedby", "aria-hidden", "autocomplete", "checked",
                     "for", "data-definition", "data-lines-on", "data-lines-off", "data-empty", "viewbox", "width",
                     "height", "cx", "cy", "r", "d"}
ADDED_ATTRIBUTES = {"data-trend"}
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
        assert "aria-hidden" not in read and "tabindex" not in read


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
    assert read["tags"] == ["path", "circle"] and "text" not in read["tags"]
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
    assert order == ["chart small", "caption", "trend-warning"]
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
    assert security.ALLOWED_TAGS == TAGS_BEFORE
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
    charts = [attributes for tag, attributes in page.elements if tag == "svg" and "class" in attributes]
    assert len(charts) == 12
    for tag, attributes in page.elements:
        for name in ("cx", "cy", "r", "x", "y", "width", "height"):
            if name in attributes:
                assert re.fullmatch(NUMBER, attributes[name]), (tag, attributes)
        if "d" in attributes:
            assert LINE_PATH.fullmatch(attributes["d"]) or attributes["d"] in ICON_PATHS, attributes
        if "viewbox" in attributes:
            assert attributes["viewbox"] in ("0 0 268 56", "0 0 24 24"), attributes
        if "class" in attributes:
            assert re.fullmatch(r"[a-z-]+(?: [a-z-]+)*", attributes["class"]), attributes
        if "data-trend" in attributes:
            assert attributes["data-trend"] in ("drawn", "too_short", "failed"), attributes
        if "id" in attributes:
            assert attributes["id"] in security.FIXED_IDS or re.fullmatch(r"t\d+(-[a-z-]+)?", attributes["id"])
    for card in read_trends(html):
        for tag, attributes in card["inside"]:
            assert tag in ("svg", "path", "circle", "p", "strong"), tag
            assert set(attributes) <= {"class", "role", "aria-label", "viewbox", "d", "cx", "cy", "r"}, attributes
            assert set((attributes.get("class") or "").split()) <= {
                "chart", "small", "line", "dot", "latest", "caption", "trend-warning", "trend-note"}, attributes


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
    assert card["areas"] == ["drawn"] and len(card["inside"]) == 5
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
