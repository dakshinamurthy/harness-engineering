"""Figures an answer states in its text, and which of them no cited query returned.

The rules are the approved requirements R-001 to R-004 of the explanation check
(.sdlc/explanation-check/feature-spec.md): what is read as a figure, what is not checked,
and when a cell of a cited result backs a figure. A false rejection costs a run a step,
so every rule here leans towards accepting honest rounding.
"""

import math
import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Context, Decimal

from harness.checks import EVIDENCE_TOLERANCE, numbers_in

# No repetition sits inside another repetition of a variable length, so a long answer cannot make these slow.
_FIGURE = re.compile(r"""
    (?P<lead> (?<![\w)]) - [$€£]? | [$€£] -? )?          # a minus sign (not the hyphen of a range) and a currency sign
    (?P<whole> \d{1,3} (?: , \d{3} )+ (?!\d) | \d+ )     # digits, with thousands separators or without
    (?P<decimals> \. \d+ )?                              # a full stop counts only when digits follow it
    (?P<magnitude> (?: k | m | bn ) (?![A-Za-z0-9_])     # 400k, 1.2m, 2bn
                 | \s? (?: thousand | million | billion ) (?![A-Za-z]) )?
    (?P<percent> % | \s? percent (?![A-Za-z]) )?
""", re.VERBOSE | re.IGNORECASE)

_NOT_CHECKED = re.compile(r"""
    ` [^`]* `                                            # quoted SQL or names
  | (?<![\d,.]) \d{4} - \d{1,2} - \d{1,2} (?!\d)         # 2026-03-01
  | (?<![\d,.]) \d{1,2} / \d{1,2} / \d{2,4} (?!\d)       # 01/03/2026
""", re.VERBOSE)

# Rounding at a figure's top digit moves it a long way: "100%" would pass for a cited 86.66 and
# "about 400k" for 352,000. Amendment A2 (.sdlc/explanation-check/technical-design.md) lets rounding
# back a figure only when the cell is also this close to it.
ROUNDING_TOLERANCE = 0.05

_POWER_OF_TEN = {"k": 3, "thousand": 3, "m": 6, "million": 6, "bn": 9, "billion": 9}
_CURRENCY_SIGNS = "$€£"

# A float cell shows at most 17 digits and is never smaller than about 1e-324, so rounding one to a
# place finer than this leaves it unchanged, and the tolerance rule has already compared the two.
_FINEST_PLACE = -400
# Wide enough to round the largest float (309 digits) to the finest place without an error.
_ROUNDING = Context(prec=800, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class Figure:
    """One figure as an answer wrote it. `place` is the place value of its last significant digit."""
    value: Decimal
    text: str
    is_percent: bool
    place: Decimal


@dataclass(frozen=True)
class _Target:
    """What a cell has to match: the figure's size, as written or divided by 100."""
    size: float
    goal: Decimal
    place: Decimal


def figures_in(text: str) -> list:
    """The figures `text` states (R-001), leaving out the ones that are not checked (R-002)."""
    readable = _NOT_CHECKED.sub(_blank, text)
    figures = []
    for match in _FIGURE.finditer(readable):
        if _touches_a_name(readable, match):
            continue
        figure = _figure_of(match)
        if not _is_small_count_or_year(match, figure.value):
            figures.append(figure)
    return figures


def unbacked_figures(texts: list, results: list) -> list:
    """The figures, as written, in order and once each, that no numeric cell of `results` matches."""
    sizes = [abs(number) for result in results for number in numbers_in(result) if math.isfinite(number)]
    unbacked = []
    for text in texts:
        for figure in figures_in(text):
            if figure.text not in unbacked and not _is_backed(figure, sizes):
                unbacked.append(figure.text)
    return unbacked


def _blank(match: re.Match) -> str:
    # Same length, so every figure keeps its position and its neighbours.
    return " " * len(match.group())


def _touches_a_name(text: str, match: re.Match) -> bool:
    """True for the digits of `q1`, `1st`, `order_lines2` or `#1042`: part of a name, not a figure."""
    before = text[match.start() - 1] if match.start() > 0 else ""
    after = text[match.end()] if match.end() < len(text) else ""
    return any(char.isalpha() or char in ("_", "#") for char in (before, after))


def _figure_of(match: re.Match) -> Figure:
    lead = match["lead"] or ""
    whole = match["whole"].replace(",", "")
    decimals = match["decimals"] or ""
    magnitude = _POWER_OF_TEN[match["magnitude"].strip().lower()] if match["magnitude"] else 0
    if decimals:
        last_digit = 1 - len(decimals)
    else:
        # R-003: the trailing zeros of a whole number count as rounding (623,000 is rounded to thousands).
        last_digit = len(whole) - len(whole.rstrip("0") or "0")
    sign = "-" if "-" in lead else ""
    return Figure(
        value=Decimal(f"{sign}{whole}{decimals}E{magnitude}"),
        text=match.group(),
        is_percent=bool(match["percent"]),
        place=Decimal(f"1E{last_digit + magnitude}"),
    )


def _is_small_count_or_year(match: re.Match, value: Decimal) -> bool:
    """R-002 (a) and (b): "top 3", "2 channels", list numbering, day numbers and years are not claims to check."""
    has_currency = any(sign in (match["lead"] or "") for sign in _CURRENCY_SIGNS)
    if has_currency or match["decimals"] or match["magnitude"] or match["percent"]:
        return False
    return 0 <= value <= 100 or 1900 <= value <= 2100


def _is_backed(figure: Figure, sizes: list) -> bool:
    return any(_matches(size, target) for target in _targets(figure) for size in sizes)


def _targets(figure: Figure) -> list:
    """A percentage is tried as written and divided by 100: 8.95% matches a cell of 8.95 or of 0.0895."""
    shifts = (0, 2) if figure.is_percent else (0,)
    return [_Target(size=float(_divided(figure.value, shift)), goal=_divided(figure.value, shift),
                    place=_divided(figure.place, shift)) for shift in shifts]


def _divided(number: Decimal, power_of_ten: int) -> Decimal:
    # Built from the digits, not by division: Decimal arithmetic would round a very long number to 28 digits.
    digits, exponent = number.as_tuple()[1:]
    return Decimal((0, digits, exponent - power_of_ten))


def _matches(size: float, target: _Target) -> bool:
    return _within_tolerance(size, target.size, EVIDENCE_TOLERANCE) or _rounds_to(size, target)


def _within_tolerance(size: float, written: float, tolerance: float) -> bool:
    # The headline check's test (checks.find_evidence), on sizes: "a drop of 35.75%" is backed by -35.75.
    scale = max(size, written, 1e-9)
    return abs(size - written) / scale <= tolerance


def _rounds_to(size: float, target: _Target) -> bool:
    """True when the cell is near the figure and, rounded to the last digit the figure shows, equals it."""
    if target.place.adjusted() < _FINEST_PLACE:
        return False
    if not _within_tolerance(size, target.size, ROUNDING_TOLERANCE):
        return False
    # Rounding moves a number by at most half a place; this keeps the exact arithmetic to the near misses.
    if abs(size - target.size) > float(target.place):
        return False
    return Decimal(repr(size)).quantize(target.place, context=_ROUNDING) == target.goal
