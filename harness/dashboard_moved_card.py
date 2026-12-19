"""The "What moved" card as HTML: its state words, the table of saved rows, the Why cell and three notes.

Design: .sdlc/monitor/technical-design.md "Page", D-10, D-11, D-21; security amendments SA-2, SA-3, SA-11;
plan P-4, P-6, P-8 and the page contract of test-plan.md; ADR 0005. The card is complete HTML at build time.
Every value passes through `text`, as element text only. Titles, units, month names and the change come from
the page's own data and the two saved amounts, never from the file's labels or its `change` fields (SA-3).
No `<a>` and no `href`: the card links nowhere (SA-2).
"""

from harness.dashboard import Dashboard
from harness.dashboard_dialogs import change_words, format_value, text
from harness.dashboard_moved import EMPTY, NONE, STALE, UNREADABLE, Moved, Pointers
from harness.monitor_shape import where_words

# D-21: a "why" is cut to this many characters on the page; the saved file keeps the whole text.
WHY_SHOWN = 600
CUT_MARK = "…"
BY_THE_AGENT = "Written by the agent"
# Review CR-3: a failed row shows one fixed phrase by kind of failure; the run's whole reason, which can hold the
# model's own words, stays in the saved file and the trace. The kind is told by how the reason starts, and every
# start below is the harness's own fixed words (pydantic_agent/run.py, harness/loop.py, monitor_why), never the
# model's. The first match wins; anything else is an unexpected error.
FAILURE_PHRASES = (
    (("Answer rejected",), "The agent's answer did not pass the checks."),
    (("Step budget", "The model kept stopping"), "The run stopped at a limit."),
    (("Can't reach", "Anthropic API error", "Model server error", "No Anthropic credentials",
      "PydanticAI stopped the run"), "The model could not be reached."),
    (("The model declined the request",), "The model declined the request."),
)
# The tool-error limit's reason starts with its count: "6 failed tool calls; stopping." (pydantic_agent/tools.py).
TOOL_ERRORS_END = " failed tool calls; stopping."
UNEXPECTED = "Unexpected error."
HEADINGS = ("Metric", "Where")
AFTER_MONTHS = ("Change", "Why", "Tile")
# The Lucide "eye" icon (https://lucide.dev), ISC licence, Copyright (c) Lucide Contributors. Drawn in the page
# itself, like the info icon; its line is set in dashboard_page.css (SA-2).
EYE_ICON = ('<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">'
            '<path d="M2.062 12.348a1 1 0 0 1 0-.696 10.75 10.75 0 0 1 19.876 0 1 1 0 0 1 0 .696 10.75 10.75 0 0 1'
            '-19.876 0"/><circle cx="12" cy="12" r="3"/></svg>')


def card_lines(moved: Moved, dashboard: Dashboard, metrics: dict, pointed: Pointers) -> list[str]:
    """The card's lines, placed between the Configure panel and the grid (P-6); `pointed` names each row's tile."""
    # P-6: the command is always the PydanticAI one, whichever command line built the page (MA-1).
    as_of = dashboard.as_of.isoformat()
    command = f"python -m pydantic_agent monitor --as-of {as_of}"
    lines = [f'<section class="moved" id="moved" data-status="{text(moved.state)}" aria-label="What moved">',
             '<h2 class="moved-title">What moved</h2>']
    lines += _state_lines(moved, as_of, command)
    if moved.saved is not None:
        if moved.saved.rows:
            lines += _table_lines(moved, dashboard, metrics, pointed)
        lines += _note_lines(moved, command)
    lines.append("</section>")
    return lines


def _state_lines(moved: Moved, as_of: str, command: str) -> list[str]:
    code = f"<code>{text(command)}</code>"
    if moved.state == NONE:
        return [f'<p class="moved-empty"><strong>{text(f"No monitor run for {as_of}.")}</strong> '
                f"Run {code} to find what moved last month.</p>"]
    if moved.state == UNREADABLE:
        # D-10: the reason is printed by the command; the card gives the one fixed sentence.
        return ['<p class="moved-empty"><strong>The saved rows could not be read.</strong> '
                f"Run the monitor again. {code}</p>"]
    lines = []
    if moved.state == STALE:
        lines.append('<p class="moved-warning"><strong>The lake was rebuilt after these rows were saved.</strong> '
                     f"Run {code} to find them again.</p>")
    if moved.state == EMPTY or not moved.saved.rows:
        months = f"between {moved.period.previous_label} and {moved.period.label}"
        lines.append(f'<p class="moved-empty"><strong>Nothing moved by the threshold</strong> {text(months)}.</p>')
    return lines


def _table_lines(moved: Moved, dashboard: Dashboard, metrics: dict, pointed: Pointers) -> list[str]:
    heads = (*HEADINGS, moved.period.previous_label, moved.period.label, *AFTER_MONTHS)
    lines = ['<div class="moved-table"><table>', "<thead><tr>"]
    lines += [f'<th scope="col">{text(head)}</th>' for head in heads]
    lines += ["</tr></thead>", "<tbody>"]
    targets = _focus_targets(dashboard, pointed)
    for number, row in enumerate(moved.saved.rows, start=1):
        # SA-2: a row's id comes from its position only.
        focus = ' tabindex="-1"' if f"m{number}" in targets else ""
        lines.append(f'<tr id="{text(f"m{number}")}"{focus}>')
        lines += _cell_lines(row, _title(row.metric, dashboard), metrics[row.metric])
        lines += [f'<td class="pick">{_icon(pointed.tiles.get(row.metric))}</td>', "</tr>"]
    lines += ["</tbody>", "</table></div>"]
    return lines


def _focus_targets(dashboard: Dashboard, pointed: Pointers) -> set:
    """P-6, review CR-7: a tile's rows button moves focus to the first of its rows, so only such a row gets
    tabindex="-1". A rows button exists only on a tile whose metric has a row; a metric with no tile has none."""
    on_the_page = {result.tile.metric for result in dashboard.results}
    return {ids.split()[0] for metric, ids in pointed.rows.items() if metric in on_the_page}


def _title(metric_name: str, dashboard: Dashboard) -> str:
    # SA-3: the title is the one the page shows on the metric's own tile, never a label from the file.
    for result in dashboard.results:
        if result.tile.key == metric_name:
            return result.tile.title
    return metric_name


def _cell_lines(row, title: str, metric) -> list[str]:
    # SA-3: the slice's name in "Where" is the file's, which the reader has checked against the metric's own.
    return [f'<th class="metric" scope="row">{text(title)}</th>',
            f'<td class="where">{text(where_words(row))}</td>',
            f'<td class="amount">{text(_amount(row.previous_value, metric.unit))}</td>',
            f'<td class="amount">{text(_amount(row.value, metric.unit))}</td>',
            f'<td class="moved-change">{_badge(row.previous_value, row.value, metric)}</td>',
            f'<td class="why">{"".join(_why_parts(row.why))}</td>']


def _icon(tile) -> str:
    """D-19: the button that shows the row's tile, or nothing when its metric has no shown tile."""
    if tile is None:
        return ""
    tile_id, title = tile
    # SA-2: a button, no link; its name is the tile's own title, as the tile shows it.
    return (f'<button class="show-tile" type="button" aria-label="{text(f"Show tile: {title}")}" '
            f'data-tile="{text(tile_id)}">{EYE_ICON}</button>')


def _amount(value, unit: str) -> str:
    # P-10 b: a value that fell to nothing has no amount this month.
    return "No rows" if value is None else format_value(value, unit)


def _badge(previous: float, value, metric) -> str:
    """The change worked out from the two saved amounts; a value that fell to nothing counts as zero (D-6)."""
    change = (value or 0) - previous
    if metric.unit == "percent":
        shown = change
    elif previous:
        shown = 100 * change / previous
    else:
        return '<span class="change flat">no comparison</span>'
    words, tone = change_words(round(abs(shown), 1), change > 0, metric.unit, metric.good_when)
    return f'<span class="change {text(tone)}">{text(words)}</span>'


def _why_parts(why) -> list[str]:
    """The four states of a "why" (D-21), with the agent's label under its own words (SA-11)."""
    shown = _shown(why.text)
    by = f'<p class="by">{text(BY_THE_AGENT)}</p>'
    if why.state == "explained":
        return [f'<p class="why-text">{text(shown)}</p>', *_caveat_parts(why.caveats), by]
    if why.state == "declined":
        return [f'<p class="why-status"><strong>The agent could not tell.</strong> {text(shown)}</p>',
                *_caveat_parts(why.caveats), by]
    if why.state == "failed":
        return [f'<p class="why-status"><strong>Explanation failed.</strong> {text(failure_phrase(why.text))}</p>']
    words = f"Not explained yet: {shown}" if shown else "Not explained yet"
    return [f'<p class="why-status">{text(words)}</p>']


def failure_phrase(reason: str) -> str:
    """Review CR-3: the fixed phrase for a failed run's reason, told by how the harness's words start it."""
    for starts, phrase in FAILURE_PHRASES:
        if reason.startswith(starts):
            return phrase
    count, _, end = reason.partition(" ")
    if count.isdigit() and f" {end}" == TOOL_ERRORS_END:
        return "The run stopped at a limit."
    return UNEXPECTED


def _caveat_parts(caveats) -> list[str]:
    if not caveats:
        return []
    return ['<ul class="caveats">', *(f"<li>{text(_shown(caveat))}</li>" for caveat in caveats), "</ul>"]


def _shown(value: str) -> str:
    """SA-2: cleaned (runs of space made one), then cut with a mark; escaping is left to `text`."""
    cleaned = " ".join(value.split())
    if len(cleaned) <= WHY_SHOWN:
        return cleaned
    return cleaned[:WHY_SHOWN - 1] + CUT_MARK


def _note_lines(moved: Moved, command: str) -> list[str]:
    saved = moved.saved
    ran_at = saved.ran_at.replace("T", " ")
    return [f'<p class="moved-note">{text(_rule_words(moved))}</p>',
            f'<p class="moved-note">{text(_who_words(saved))}</p>',
            f'<p class="moved-note">{text(f"The monitor ran at {ran_at}. Run it again with")} '
            f"<code>{text(command)}</code>.</p>"]


def _rule_words(moved: Moved) -> str:
    """P-8: the rule with the saved settings, "N of M that passed are shown", and the new values left out."""
    saved, period = moved.saved, moved.period
    settings = saved.settings
    points = f"{settings['threshold_points']:g} point{'' if settings['threshold_points'] == 1 else 's'}"
    words = (f"A row is a change of {settings['threshold_percent']:g}% or more, or {points} or more for a rate, "
             f"between {period.previous_label} and {period.label}, for a whole metric or for one value of one "
             f"slice. Values under {settings['min_share_percent']:g}% of their metric are skipped, with at most "
             f"{settings['rows_per_metric']} rows per metric. {len(saved.rows)} of {saved.candidates} that passed "
             "are shown.")
    # Review CR-9: the count holds values with zero the month before too, and whole metrics; arbiter A-3: values
    # the data holds as NULL or empty are counted apart.
    words += _left_out(saved.new_values_left_out, "with nothing, or zero, the month before")
    return words + _left_out(saved.blank_values_left_out, "with an empty or missing slice value")


def _left_out(count: int, which: str) -> str:
    if count == 0:
        return ""
    if count == 1:
        return f" 1 value {which} was left out."
    return f" {count} values {which} were left out."


def _who_words(saved) -> str:
    """SA-11, P-8: who wrote "why", with which model, and that figures were checked and reasoning was not."""
    if not saved.model:
        return 'No row was sent to the agent, so no "why" was written.'
    model = saved.model
    return (f'"Why" is written by the agent ({saved.agent}) with the profile {model["name"]} ({model["model"]}) '
            f"for the first {saved.settings['explain_rows']} rows. Its figures were checked against the queries it "
            "ran; its reasoning was not. A text cut here is whole in the saved file.")
