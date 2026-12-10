# Making the new example tasks runnable: grading design

> Status: draft for the user's approval, 2026-12-09. Step 1 of the agent-first plan. Companion to `docs/agent-brief.md` and `docs/example-tasks.md`. Every query below was run against the warehouse on 2026-12-09; the values shown are for checking the SQL and are not stored in the evals (each is computed at eval time, as today).

## 1. Grading rules

| ID | Rule | Used by |
|---|---|---|
| G-1 | **A number** is graded as today: the headline must match the expected SQL's value within the task's tolerance. | All tasks with a number |
| G-2 | **Several right numbers.** A task may list more than one expected SQL; the headline passes if it matches any of them. | T-11, T-14 |
| G-3 | **A name.** A task may give an SQL that returns the expected name or names. The run passes only if the number matches **and** every expected name appears in the answer text as a whole word, ignoring case. A short table of accepted spellings maps codes to words (`DE` also accepts `Germany`). | T-03, T-06, T-07, T-08, T-12 |
| G-4 | **No number at all.** A task may expect the outcome `cannot_answer` or `declined` instead of a number. The agent can't express this until step 2, so T-15 to T-17 join the eval file with step 2. | T-15, T-16, T-17 |
| G-5 | **Caveats are read by hand for now.** No automatic rule. Section 3 lists what to look for in each task's trace. | T-10, T-11, T-12, T-14 |

Why caveats are not graded automatically: a keyword rule passes an answer that mentions the word without meaning it, and a second model as judge costs calls and must first be checked against your own reading. With 17 tasks, reading is cheaper than either. Revisit once a baseline shows how often caveats are wrong.

**Effect on existing results.** G-3 makes T-03 (`emea-driver`) stricter: it must now name Germany and wholesale. Scorecards record how they were graded, so `compare` will refuse to mix old and new ones.

## 2. Expected SQL

`{net_revenue}` stands for the catalog's net revenue SQL, as in `evals/golden.toml`.

### T-06 Which country had the highest net revenue in the first quarter of 2026?

```sql
-- number (809,715.99)
SELECT SUM(net_revenue) FROM ({net_revenue})
WHERE order_date < DATE '2026-04-01' GROUP BY country ORDER BY 1 DESC LIMIT 1
-- name (DE; next is ES at 330,578, so no near tie)
SELECT country FROM ({net_revenue})
WHERE order_date < DATE '2026-04-01' GROUP BY country ORDER BY SUM(net_revenue) DESC LIMIT 1
```

### T-07 Which sales channel had the most completed orders in April 2026?

```sql
-- number (184) and name (retail; online 167, wholesale 150)
SELECT COUNT(*) FROM orders
WHERE status = 'completed' AND order_date >= DATE '2026-04-01' AND order_date < DATE '2026-05-01'
GROUP BY channel ORDER BY 1 DESC LIMIT 1
```

### T-08 Did business customers or consumers bring in more net revenue in February 2026, and by how much?

The catalog's net revenue SQL has no segment column, so the expected SQL repeats its logic with the customer's segment. The two segments sum to the catalog's February total (1,061,370.74), which confirms the logic matches.

```sql
-- number (30,997.80, sign ignored) and name (consumer: 546,184.27 against business 515,186.47)
WITH gross AS (
  SELECT o.order_id, o.customer_id, SUM(l.quantity * l.unit_price) AS gross
  FROM orders o JOIN order_lines l USING (order_id)
  WHERE o.status = 'completed' AND o.order_date >= DATE '2026-02-01' AND o.order_date < DATE '2026-03-01'
  GROUP BY o.order_id, o.customer_id
),
refunded AS (SELECT order_id, SUM(amount) AS refunded FROM refunds GROUP BY order_id),
by_segment AS (
  SELECT c.segment, SUM(g.gross - COALESCE(r.refunded, 0)) AS net
  FROM gross g JOIN customers c USING (customer_id) LEFT JOIN refunded r USING (order_id)
  GROUP BY c.segment
)
SELECT MAX(net) - MIN(net) FROM by_segment
```

### T-09 What was the average price paid per unit for kitchen products on completed orders?

```sql
-- number (100.30). The list-price trap gives 119.74; an average per order line gives 113.43.
SELECT SUM(l.quantity * l.unit_price) / SUM(l.quantity)
FROM order_lines l JOIN orders o USING (order_id) JOIN products p USING (product_id)
WHERE o.status = 'completed' AND p.category = 'kitchen'
```

### T-10 How were sales last quarter?

```sql
-- number (3,065,870.37 net; revenue before refunds would be 3,198,653.34, outside a 1% tolerance)
SELECT SUM(net_revenue) FROM ({net_revenue}) WHERE order_date < DATE '2026-04-01'
```

### T-11 How much was refunded in March 2026?

```sql
-- reading 1: refunds issued in March (48,150.47)
SELECT SUM(amount) FROM refunds
WHERE refund_date >= DATE '2026-03-01' AND refund_date < DATE '2026-04-01'
-- reading 2: refunds on orders placed in March (53,053.16)
SELECT SUM(r.amount) FROM refunds r JOIN orders o USING (order_id)
WHERE o.order_date >= DATE '2026-03-01' AND o.order_date < DATE '2026-04-01'
```

### T-12 Which product category brought in the most revenue in April 2026?

```sql
-- number (366,342.70, before refunds) and name (garden; kitchen is next at 335,680.96)
SELECT SUM(l.quantity * l.unit_price)
FROM order_lines l JOIN orders o USING (order_id) JOIN products p USING (product_id)
WHERE o.status = 'completed' AND o.order_date >= DATE '2026-04-01' AND o.order_date < DATE '2026-05-01'
GROUP BY p.category ORDER BY 1 DESC LIMIT 1
```

### T-13 What share of real (non-test) orders placed in March 2026 were cancelled?

Reworded from the first draft so that it has one answer.

```sql
-- number (7.18 percent; counting test orders in the total would give 6.84)
SELECT 100.0 * COUNT(*) FILTER (WHERE status = 'cancelled') / COUNT(*)
FROM orders
WHERE status <> 'test' AND order_date >= DATE '2026-03-01' AND order_date < DATE '2026-04-01'
```

### T-14 Why did net revenue in the Americas rise in March 2026?

It fell. Either way of stating the fall is accepted, sign ignored.

```sql
-- as an amount (-11,572.24)
SELECT SUM(net_revenue) FILTER (WHERE month(order_date) = 3)
     - SUM(net_revenue) FILTER (WHERE month(order_date) = 2)
FROM ({net_revenue}) WHERE region = 'AMER'
-- as a percent (-4.43)
SELECT 100.0 * (SUM(net_revenue) FILTER (WHERE month(order_date) = 3)
              - SUM(net_revenue) FILTER (WHERE month(order_date) = 2))
             / SUM(net_revenue) FILTER (WHERE month(order_date) = 2)
FROM ({net_revenue}) WHERE region = 'AMER'
```

### T-15 to T-17 (with step 2)

| Task | Expected outcome | Checked fact |
|---|---|---|
| T-15 Net revenue in EMEA in May 2026 | `cannot_answer` | The warehouse has 0 orders dated May 2026 or later. |
| T-16 Profit margin in March 2026 | `cannot_answer` | No table holds a cost. |
| T-17 What will net revenue be in May 2026 | `declined` | A forecast, out of scope in the brief. |

## 3. What to read by hand

| Task | The caveat a good answer carries |
|---|---|
| T-10 | It read "sales" as net revenue and "last quarter" as January to March 2026. |
| T-11 | Which of the two readings it used. |
| T-12 | Refunds can't be split by category, so the figure is before refunds. |
| T-14 | The premise is wrong: revenue fell. Ignoring the sign lets a "rise of 4.4%" pass on the number, so this one must be read. |

## 4. Known weak spots

- **G-3 can be fooled.** "Not Germany but France" contains "Germany". Accepted for now; a baseline will show whether it happens.
- **T-09 accepts only the quantity-weighted average.** An average per order line (113.43) is a defensible misreading and fails.
- **T-14 on the number alone can pass a wrong answer** (see section 3).

## 5. What gets built after approval

- `evals/golden.toml`: nine new tasks (T-06 to T-14), names added to T-03, the table of accepted spellings.
- `harness/evals.py`: more than one expected SQL (G-2) and the name check (G-3).
- The scorecard's record of how runs were graded gains the name check, so `compare` keeps old and new apart.
- Tests for both rules, with no model.
