"""A tile's line as SVG written at build time: the card's line area that holds it or says why there is none,
and the Trend pop-up's full chart with its table of points.

Design: .sdlc/chart-output/technical-design.md D-1, D-3, D-4, D-5, D-9, D-10, SA-1, SA-2; plan decisions P-2, P-3,
P-6, P-8, P-9; spec R-001 to R-006; ADR 0006. No chart library: the page holds finished markup, every month's
marker and label included, and dashboard_charts.js only shows one marker at a time (SA-1).
SA-2: a word (a title, a warning, a reason) goes only into element text or `aria-label`, and a month's label
into its marker's one `data-label`, each through `text`.
Geometry and `class` hold numbers this module formats and fixed words. Colours are in dashboard_page.css only.
SA-4, I-12: the points come from dashboard_trends, so each value is None or a finite number.
"""

from dataclasses import dataclass
from itertools import groupby

from harness.dashboard_dialogs import format_value, text
from harness.dashboard_periods import MONTH_NAMES, short_month_label
from harness.dashboard_trends import DRAWN, FAILED, TOO_SHORT, Trend, TrendPoint

# R-005 and R-006: what the line area says where the line would be.
TOO_SHORT_WORDS = "Not enough complete months for a trend"
FAILED_WORDS = "Trend could not be drawn"
# D-9: the scale runs from the lowest to the highest value, with this share of their distance kept clear at
# each end, so the line never touches the frame. The signed-off prototype used the same share.
MARGIN = 0.12
# The latest month's dot is the larger one, so it stands out without a second colour (D-4).
LATEST_RADIUS = 4
DOT_RADIUS = 2.5
# D-9: said under the full chart, because its scale is fitted to the data.
SCALE_WORDS = "The scale fits the data and does not start at zero."
# D-5: a month of the range with no value, in the table of points. A missing value is not zero.
NO_ROWS_WORDS = "No rows"
# How far a printed value sits left of the line's first month, and a printed word below its own place.
TICK_GAP = 8
TEXT_DROP = 4
# How far a marker's vertical line reaches past the top and the foot of the line's own room, as in the prototype.
CROSS_REACH = 4
# D-10, SA-6: the line a point is read on, empty until the script copies a marker's label into it. It has its
# own class, never `status`, which the copy code writes to. Review CR-6: it is a polite live region, so a
# screen reader says the reading when the script changes it; it has no role, so `status` stays the copy line's.
READING_LINE = '<p class="reading" aria-live="polite"></p>'


@dataclass(frozen=True)
class Frame:
    """A chart's size in its own units; the page scales it to the card's width (dashboard_page.css)."""
    # A fixed word, written as the chart's class (test-plan.md, "Page contract").
    name: str
    width: int
    height: int
    # The room kept clear left and right of the line, and above and below it.
    side: int
    edge: int
    # Further room on the left for the scale's printed values and at the foot for the months' names.
    # A frame with no foot has no axes (D-9: only the full chart prints them).
    left: int = 0
    foot: int = 0


# The small line's size in the signed-off prototype (prototype/v2): no axes, so little room around it.
SMALL = Frame("small", 268, 56, 6, 7)
# The full chart's size in the prototype, with more room on the left: a currency value is longer than its made-up ones.
FULL = Frame("full", 680, 260, 20, 14, left=80, foot=16)


def small_line(trend: Trend, title: str, unit: str) -> list[str]:
    """The card's line area for a tile that has a trend (P-3): the line, its caption and warning, or a note."""
    if trend.status == DRAWN:
        state = DRAWN
        inside = [chart(trend.points, title, unit, SMALL), READING_LINE,
                  f'<p class="caption">{text(_caption(trend))}</p>']
        if trend.message:
            # D-3: the metric layer's warning about data that has not fully arrived sits under the line.
            inside.append(f'<p class="trend-warning">{text(trend.message)}</p>')
    elif trend.status == TOO_SHORT:
        state, inside = TOO_SHORT, [f'<p class="trend-note">{text(TOO_SHORT_WORDS)}</p>']
    else:
        # R-006: anything that is not a line or too little history reads as a failure, with its reason.
        state = FAILED
        inside = [f'<p class="trend-note"><strong>{text(FAILED_WORDS)}</strong> {text(trend.message)}</p>']
    # P-8: none of these classes is one the tile's own parts use, so a tile reads as it did (R-008).
    return [f'<div class="trend-area" data-trend="{text(state)}">', *inside, "</div>"]


def trend_body(trend: Trend, title: str, unit: str) -> list[str]:
    """The chart-and-table part of a drawn trend's pop-up (R-003, P-2): dashboard_page hands it to `trend_dialog`."""
    lines = [chart(trend.points, title, unit, FULL), READING_LINE, f'<p class="scale">{text(SCALE_WORDS)}</p>']
    if trend.message:
        # D-3: the same warning as under the small line.
        lines.append(f'<p class="trend-warning">{text(trend.message)}</p>')
    lines += ['<table class="points">', "<thead><tr><th>Month</th><th>Value</th></tr></thead>", "<tbody>"]
    for point in trend.points:
        value = NO_ROWS_WORDS if point.value is None else format_value(point.value, unit)
        lines.append(f"<tr><td>{text(short_month_label(point.month))}</td><td>{text(value)}</td></tr>")
    return [*lines, "</tbody>", "</table>"]


def chart(points: tuple[TrendPoint, ...], title: str, unit: str, frame: Frame) -> str:
    """One chart as an SVG element. The points must hold at least one value, as a drawn trend's do (D-5)."""
    places = _places(points, frame)
    # D-5: a gap breaks the line, so each unbroken run of months is drawn on its own.
    runs = [list(run) for valued, run in groupby(places, key=lambda place: place is not None) if valued]
    values = [point.value for point in points if point.value is not None]
    # R-002, P-9 (b): the points counted are the months with a value; the latest is the last of them.
    name = f"{title} by month, {len(values)} points, latest {format_value(values[-1], unit)}"
    # The axes come first, so the line is drawn over the level lines.
    marks = _axes(points, unit, frame) if frame.foot else []
    marks += [_run_mark(run) for run in runs]
    marks.append(_circle("latest", runs[-1][-1], LATEST_RADIUS))
    # D-10: the markers come last, so the one the script shows is drawn over the line and the latest dot.
    marks += [_marker(point, place, unit, frame) for point, place in zip(points, places) if place is not None]
    # SA-2: no <title>, no xmlns, no style; the name is an attribute, escaped where it is placed.
    # D-10: the Tab key reaches a chart, so its points can be read with the arrow keys.
    return (f'<svg class="chart {text(frame.name)}" role="img" tabindex="0" aria-label="{text(name)}" '
            f'viewBox="0 0 {text(frame.width)} {text(frame.height)}">{"".join(marks)}</svg>')


def _places(points: tuple[TrendPoint, ...], frame: Frame) -> list:
    """Where each month sits: (x, y) in the frame's units, or None for a gap. Months are spaced evenly (D-9)."""
    values = [float(point.value) for point in points if point.value is not None]
    bounds = (min(values), max(values))
    return [None if point.value is None else (_across(index, len(points), frame), _down(point.value, bounds, frame))
            for index, point in enumerate(points)]


def _across(index: int, count: int, frame: Frame) -> float:
    """How far right a month sits: the first at the line's left end, the last at its right end."""
    start = frame.side + frame.left
    return start + index * (frame.width - frame.side - start) / max(count - 1, 1)


def _down(value, bounds: tuple, frame: Frame) -> float:
    """How far down a value sits on the fitted scale (D-9): the highest near the top, the lowest near the foot."""
    low, high = bounds
    # Equal values have no distance to take a share of; a margin of its own puts the flat line in the middle.
    margin = (high - low or 1.0) * MARGIN
    share = (high + margin - float(value)) / (high - low + 2 * margin)
    return frame.edge + share * (frame.height - 2 * frame.edge - frame.foot)


def _axes(points: tuple[TrendPoint, ...], unit: str, frame: Frame) -> list[str]:
    """The full chart's level lines with their values, lowest first, and each month's name under its place (D-9)."""
    values = [point.value for point in points if point.value is not None]
    # The lowest and highest are the data's own values, printed as the table prints them; equal values are one level.
    low, high = min(values), max(values)
    levels = [low] if low == high else [low, (float(low) + float(high)) / 2, high]
    left, right = _number(_across(0, 2, frame)), _number(_across(1, 2, frame))
    marks, printed = [], []
    for level in levels:
        down, label = _down(level, (float(low), float(high)), frame), format_value(level, unit)
        marks.append(f'<line class="grid" x1="{left}" x2="{right}" y1="{_number(down)}" y2="{_number(down)}"/>')
        # Review CR-4: close values can round to the same words; the same value at two heights reads as a
        # broken scale, so each is printed once, at the lowest level that has it. The level lines all stay.
        if label in printed:
            continue
        printed.append(label)
        marks.append(f'<text class="tick" x="{_number(frame.side + frame.left - TICK_GAP)}" '
                     f'y="{_number(down + TEXT_DROP)}">{text(label)}</text>')
    for index, point in enumerate(points):
        marks.append(f'<text class="month" x="{_number(_across(index, len(points), frame))}" '
                     f'y="{_number(frame.height - TEXT_DROP)}">{text(_axis_month(index, point.month))}</text>')
    return marks


def _axis_month(index: int, month) -> str:
    # The year is named where it starts: on the first month and on each January. The table names it on every row.
    return short_month_label(month) if index == 0 or month.month == 1 else MONTH_NAMES[month.month - 1][:3]


def _run_mark(run: list) -> str:
    """One unbroken run of months: a line, or a dot for a month with a gap on both sides (D-5)."""
    if len(run) == 1:
        return _circle("dot", run[0], DOT_RADIUS)
    steps = " L".join(f"{_number(x)},{_number(y)}" for x, y in run)
    return f'<path class="line" d="M{steps}"/>'


def _marker(point: TrendPoint, place: tuple, unit: str, frame: Frame) -> str:
    """One month's marker (R-004, D-10): its vertical line, its dot and the words the script copies when it is shown.

    SA-1: the build draws the vertical line once per month, so the script moves nothing. Both parts stand on
    the month's own place across, so the marker's middle on screen is its month's (P-6).
    """
    across = _number(place[0])
    # The label is the month and the value as the pop-up's table prints them, and nothing else (SA-2).
    label = f"{short_month_label(point.month)}: {format_value(point.value, unit)}"
    top, foot = frame.edge - CROSS_REACH, frame.height - frame.foot - frame.edge + CROSS_REACH
    return (f'<g class="marker" data-label="{text(label)}">'
            f'<line class="cross" x1="{across}" x2="{across}" y1="{_number(top)}" y2="{_number(foot)}"/>'
            f'{_circle("point", place, LATEST_RADIUS)}</g>')


def _circle(name: str, place: tuple, radius) -> str:
    x, y = place
    return f'<circle class="{text(name)}" cx="{_number(x)}" cy="{_number(y)}" r="{text(radius)}"/>'


def _number(value: float) -> str:
    """A coordinate as the page holds it: one decimal, formatted here and nowhere else (SA-2)."""
    return text(f"{value:.1f}")


def _caption(trend: Trend) -> str:
    """The range the line covers and, when a month is open, that it is not drawn (R-001, P-9 (a))."""
    first, last = trend.points[0].month, trend.points[-1].month
    # Within one year the year is said once, at the end: "Jan to Mar 2026".
    start = short_month_label(first) if first.year != last.year else MONTH_NAMES[first.month - 1][:3]
    words = f"By month, {start} to {short_month_label(last)}"
    if trend.open_month is None:
        return words
    still_open = trend.open_month
    return f"{words} · {MONTH_NAMES[still_open.month - 1]} {still_open.year} is still open and is not drawn"
