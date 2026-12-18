# Prototype feedback: chart-output

Decided by the user before the prototype (2026-12-17): new feature; charts on dashboard tiles first, a chart in the agent's answer deferred ("Both, dashboard first"); trend line only; prototype first.

Questions the prototype answers (agreed 2026-12-17):

1. Where does the trend sit: a small line inside every tile, or a small line plus a "Trend" pop-up with a full chart, axes and the data?
2. Which grain reads best when the data runs January to April 2026: by month (4 points) or by week (about 17)?
3. Is a period that is still incomplete clear on the line?

## v1 (2026-12-17)

Built on the styles of the approved dashboard prototype (`../dashboard-tile/prototype/v4`). Configure tiles and the Query pop-up are left out. No feedback yet.

Orchestrator's notes for the user:

- An incomplete period of a summed metric (revenue, orders, units) always plunges, because part of a period is less than a whole one. v1 draws it dashed with a hollow point and a note. Leaving the incomplete point off the line is the alternative.
- The headline number stays "last complete month against the month before" whatever the grain of the line.
- The line's vertical scale fits the data, not zero, so small moves look large on the small line.
- Keyboard: a focused chart shows its latest point and the arrow keys move along it. The focus case was not seen working in the scripted check (the arrow keys were); a real key press is untested.

### Feedback on v1

The user's message, verbatim: "B, by month"

| # | Feedback | Mark | Result |
|---|---|---|---|
| F-1 | "B" (question 1) | requirement | A small line in every tile plus a "Trend" pop-up with the full chart, axes and the table of points. Variant A alone is dropped. |
| F-2 | "by month" (question 2) | requirement | The line is drawn by month. By week is not built in the first version. |

Question 3 (the incomplete period) was not answered in this message.

Answers given with the sign-off question (2026-12-17):

| # | Question | The user's answer | Mark |
|---|---|---|---|
| F-3 | Sign off v1 with B and by month? | "Build v2 first" | change |
| F-4 | How should the line treat the open month? | "Leave it off the line (Recommended)" | change |
| F-5 | Vertical scale | "Fit the data, axis labelled in pop-up (Recommended)" | requirement (already so in v1; v2 says it in the pop-up) |
| F-6 | Must-not rules (four offered, tick to keep) | Kept only "A failed chart never hides the tile" | change: v2 shows one tile whose trend failed |

## v2 (2026-12-17)

Only the agreed variant: a small line in each tile plus the Trend pop-up, by month. The open month is not drawn and a caption says so. "Active customers" shows a failed trend with its number intact. No feedback yet.

Signed off by the user on 2026-12-17: "Sign off v2".
