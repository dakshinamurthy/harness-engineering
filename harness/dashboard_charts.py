"""A tile's line as SVG written at build time, and the card's line area that holds it or says why there is none.

Design: .sdlc/chart-output/technical-design.md D-1, D-3, D-4, D-5, D-9, SA-2; plan decisions P-3, P-8, P-9;
spec R-001, R-002, R-005, R-006; ADR 0006. No chart library and no script: the page holds finished markup.
SA-2: a word (a title, a warning, a reason) goes only into element text or `aria-label`, through `text`.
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


# The small line's size in the signed-off prototype (prototype/v2): no axes, so little room around it.
SMALL = Frame("small", 268, 56, 6, 7)


def small_line(trend: Trend, title: str, unit: str) -> list[str]:
    """The card's line area for a tile that has a trend (P-3): the line, its caption and warning, or a note."""
    if trend.status == DRAWN:
        state = DRAWN
        inside = [chart(trend.points, title, unit, SMALL), f'<p class="caption">{text(_caption(trend))}</p>']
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


def chart(points: tuple[TrendPoint, ...], title: str, unit: str, frame: Frame) -> str:
    """One chart as an SVG element. The points must hold at least one value, as a drawn trend's do (D-5)."""
    places = _places(points, frame)
    # D-5: a gap breaks the line, so each unbroken run of months is drawn on its own.
    runs = [list(run) for valued, run in groupby(places, key=lambda place: place is not None) if valued]
    values = [point.value for point in points if point.value is not None]
    # R-002, P-9 (b): the points counted are the months with a value; the latest is the last of them.
    name = f"{title} by month, {len(values)} points, latest {format_value(values[-1], unit)}"
    marks = [_run_mark(run) for run in runs]
    marks.append(_circle("latest", runs[-1][-1], LATEST_RADIUS))
    # SA-2: no <title>, no xmlns, no style; the name is an attribute, escaped where it is placed.
    return (f'<svg class="chart {text(frame.name)}" role="img" aria-label="{text(name)}" '
            f'viewBox="0 0 {text(frame.width)} {text(frame.height)}">{"".join(marks)}</svg>')


def _places(points: tuple[TrendPoint, ...], frame: Frame) -> list:
    """Where each month sits: (x, y) in the frame's units, or None for a gap. Months are spaced evenly (D-9)."""
    values = [float(point.value) for point in points if point.value is not None]
    low, high = min(values), max(values)
    # Equal values have no distance to take a share of; a margin of its own puts the flat line in the middle.
    margin = (high - low or 1.0) * MARGIN
    step = (frame.width - 2 * frame.side) / max(len(points) - 1, 1)
    room = frame.height - 2 * frame.edge
    places = []
    for index, point in enumerate(points):
        if point.value is None:
            places.append(None)
            continue
        down = (high + margin - float(point.value)) / (high - low + 2 * margin)
        places.append((frame.side + index * step, frame.edge + down * room))
    return places


def _run_mark(run: list) -> str:
    """One unbroken run of months: a line, or a dot for a month with a gap on both sides (D-5)."""
    if len(run) == 1:
        return _circle("dot", run[0], DOT_RADIUS)
    steps = " L".join(f"{_number(x)},{_number(y)}" for x, y in run)
    return f'<path class="line" d="M{steps}"/>'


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
