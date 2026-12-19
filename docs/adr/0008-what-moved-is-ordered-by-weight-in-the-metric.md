# ADR 0008: What moved is ordered by weight in the metric

Date: 2026-12-19 · Status: Accepted · Feature: monitor (design D-4, D-5, D-6)

## Decision

A row is one metric, whole or for one slice value, compared between the last complete month and the month before. Rows
are ordered by weight: the size of the row's change multiplied by its share of the metric.

- Size is the absolute percent change. For a metric measured in percent it is the absolute change in points.
- Share is 1 for a whole metric. For a slice value it is that value's share of the metric in the month before. A ratio has
  no share of its own, so it borrows the share of the amount it is divided by.
- A slice value with a share under 5% is skipped. A value that fell to nothing is a row at -100%. A value with nothing the
  month before is not a row.

Rows are still shown in percent or points. Only their order uses weight.

## Why

The user first chose to order by percent change. A trial on the sample data for March against February gave a table of
rate and small-count swings (a refund rate up 1,219% in one country, cancelled orders from 2 to 7), and it left out
Germany's net revenue fall of 269,030, the largest real move. About 131 rows passed the 10% threshold, so the order
decides what the user sees. Weight ranks a row by how much of the whole metric it moved, and the user chose it on that
evidence.

## Consequences

Rates seldom reach the top of the table, because points are small numbers. A large percent change in a small slice ranks
low on purpose. If rates need their own place, that is a new rule to decide, not a change to this one.
