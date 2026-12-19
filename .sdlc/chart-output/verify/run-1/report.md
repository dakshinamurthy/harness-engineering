# Verify run 1: chart-output

> 2026-12-19, by the orchestrator, during the unattended run. Commit under test: `c3297e4` on `feature/chart-output`. Nothing was pushed.

## Result

**Passed, with one finding for the user (V-1).** Every line of the definition of done for verify holds. No real-model run is needed: the feature changes nothing the model sees.

| Definition of done | Result |
|---|---|
| The suite is green on the commit | 1744 passed, 0 failed (orchestrator's run, `pytest -q`, not narrowed) |
| The feature's main command passes an offline run | `python -m pydantic_agent dashboard --as-of DATE` exited 0 with no key set for 2026-05-14, 2026-04-30 and 2026-02-10; each printed only the page's path |
| A real-model run | Not required |

## What was checked, and how

Pages were built in the worktree from a lake built there (`init-lake --as-of` for the three dates), then opened from disk in the app's Browser pane. Clicks, pointer moves and key presses were real input; values were read from the page.

| Check | Result |
|---|---|
| A line on every tile with a number (R-001), as of 2026-05-14 | 11 cards, 11 small charts, all "drawn". Caption: "By month, Jan to Apr 2026 · May 2026 is still open and is not drawn" |
| No open-month text when the as-of date ends a month (2026-04-30) | Caption on every card: "By month, Jan to Apr 2026" |
| Too little history (R-005), as of 2026-02-10 | 11 cards read "Not enough complete months for a trend"; no chart, no Trend button; exit 0 |
| Colour (D-4) | The line's computed colour is rgb(26, 128, 98), which is `#1a8062` |
| Pointing at a line (R-004) | Pointer over the second month of Refund rate: reading "Feb 2026: 3.7%", one marker shown. Moving away: reading empty, no marker |
| Hidden markers report their place (plan P-6's premise) | Yes: a hidden marker has a position and size on screen, and the nearest-point reading above worked |
| Keyboard (R-004, spec O-5, design OQ-1) | Tab reaches the chart; focus ring 3 px; reading shows the latest, "Apr 2026: 4.0%". Left arrow: "Mar 2026: 6.1%". Five more: stops at "Jan 2026: 3.2%". Right arrow six times: stops at "Apr 2026: 4.0%". Tab away: reading empty |
| Trend pop-up (R-003) | Opened with Enter on the Trend button. Heading "Refund rate by month · as of 2026-05-14"; axis values 3.2%, 4.7%, 6.1%; months Jan 2026, Feb, Mar, Apr; the scale sentence; table rows Jan 3.2%, Feb 3.7%, Mar 6.1%, Apr 4.0% |
| Pop-up closes three ways, focus returns | Escape, the Close button and a click outside each closed it; focus went back to that card's Trend button each time |
| Arrow keys inside the pop-up | Two left presses: "Feb 2026: 3.7%" |
| The trend's query (D-6, SA-6) | One query block and one status line. Request: refund_rate, 2026-01-01 to 2026-04-30, every month. Source: `as_of=2026-05-14.duckdb`. Copy query showed "Copied" |
| Late-arriving data shows (R-009's example) | April refund rate reads 2.9% as of 2026-04-30 and 4.0% as of 2026-05-14 |
| 375 px wide | No sideways scroll on the page or in the pop-up; the small chart is 309 px wide |
| Console | No message and no policy violation on either page |
| No path in the page | No "/Users/" in the 2026-05-14 page |

## Finding

| # | Finding | Severity | Detail |
|---|---|---|---|
| V-1 | At 375 px the Trend pop-up's axis text is about 6 px tall | Minor | The full chart scales down with the pop-up, and its 12-unit text scales with it. The values and months are hard to read on the chart at phone width. The table under the chart lists every value at normal size, so nothing is lost. A fix would be a larger text size or fewer labels at narrow widths. Not fixed: it is the user's call. |

## Observed, as designed

- Opening a Trend pop-up puts keyboard focus on its chart, so the latest point's reading shows at once.
- The clipboard was overwritten by the Copy query check.

## Not checked

- A failed trend, a gap month and a warning under the line on a real page. They need other dates or a broken lake; offline tests cover them (TC-103, TC-108, E2E-102, E2E-104).
- A switched-off tile's trend after switching it on.
- Touch input, a second browser, greyscale, a screen reader.
- The page as of 2027-07-10 named in the test plan's manual case M-27.
