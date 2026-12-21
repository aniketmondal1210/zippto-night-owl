# Zippto Night Owl — Answer Table (12 questions)

Definitions: **Night** = 00:00–04:00 IST, **since launch** = on/after 28 Sep 2026 00:00 IST.
All answers are on cleaned, delivered orders (deduplicated by `order_id`, test orders removed,
city spellings canonicalised after trimming whitespace, `legacy_pos` UTC timestamps converted
to IST). Refunds (negative rows, `order_id` + `-R`) are linked back to the original delivered
order, so they are attributed to that order's city/night/week — not to the refund row's own
timestamp, which is 6 hours later. Full runnable SQL (verified in DuckDB against the raw CSVs)
is in [`sql/answers.sql`](sql/answers.sql); the cleaning views `orders_clean` and `delivered`
defined there are used by every query below. `analysis.py` reproduces the same numbers in pandas.

| # | Question | Answer |
|---|----------|--------|
| 1 | Delivered orders after cleaning (all 16 weeks) | **316,981** |
| 2 | Net GMV by city since launch, ranked | **1. Bengaluru ₹3,21,23,771.74** (58,749 orders) · **2. Mumbai ₹2,91,64,027.49** (53,326) · **3. Gurugram ₹1,70,17,372.66** (31,009) · **4. Hyderabad ₹1,68,15,852.52** (30,642) |
| 3 | Share of orders since launch that are night orders | **16.89%** (29,343 of 173,726) |
| 4 | AOV (GMV) night vs day since launch | **Night ₹475.08 · Day ₹575.30** |
| 5 | On-time % night vs day since launch | **Night 80.31% · Day 66.58%** |
| 6 | Contribution margin per order night vs day since launch | **Night −₹21.52 · Day +₹97.17** |
| 7 | City with most negative contribution per night order | **Hyderabad (−₹52.14/order)** |
| 8 | Night repeat rate (≥2 night orders) | **85.72%** (7,687 of 8,968 night customers) |
| 9 | Refund rate (refunded GMV / GMV) night vs day | **Night 2.72% · Day 1.81%** |
| 10 | Duplicate order rows removed | **3,702** |
| 11 | Raw rows with UTC timestamps | **102,224** |
| 12 | Experiment: night orders per assigned user, free-delivery vs control, % lift | **Free delivery 0.7467 · Control 0.6501 · Lift +14.85%** |

## Queries

**Q1 — 316,981**
```sql
SELECT COUNT(*) AS delivered_orders_clean FROM delivered;
```

**Q2 — Net GMV by city since launch**
```sql
SELECT city_clean, COUNT(*) AS orders, SUM(gmv) AS gmv,
       SUM(refund_amount) AS refunds, SUM(net_gmv) AS net_gmv
FROM delivered WHERE since_launch
GROUP BY city_clean ORDER BY net_gmv DESC;
```

**Q3 — Night share 16.89%**
```sql
SELECT 100.0 * AVG(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_share_pct,
       SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_orders, COUNT(*) AS total_orders
FROM delivered WHERE since_launch;
```

**Q4 — AOV night ₹475.08 / day ₹575.30**
```sql
SELECT is_night, COUNT(*) AS orders, AVG(gmv) AS aov
FROM delivered WHERE since_launch GROUP BY is_night;
```

**Q5 — On-time % night 80.31% / day 66.58%**
```sql
SELECT is_night, 100.0 * AVG(CASE WHEN delivered_minutes <= promised_minutes
                                 THEN 1 ELSE 0 END) AS on_time_pct
FROM delivered WHERE since_launch GROUP BY is_night;
```

**Q6 — Contribution/order night −₹21.52 / day +₹97.17**
Net revenue = `0.22*(GMV − discount) + delivery_fee`; minus rider cost by IST hour, ₹7 packaging,
and night store cost (16 night-enabled stores × 56 nights × ₹2,300 = ₹20,60,800, charged for every
store-night including any with no orders — in this data all 896 store-nights had orders, minimum 10).
```sql
WITH econ AS (
    SELECT d.is_night,
           0.22 * (d.gmv - d.discount) + d.delivery_fee
             - c.rider_cost_per_order - 7 AS contribution_pre_store
    FROM delivered d
    JOIN cost_rider_by_hour c ON c.hour = d.hour_ist
    WHERE d.since_launch
)
SELECT is_night, COUNT(*) AS orders,
       AVG(contribution_pre_store) AS pre_store_per_order,
       (SUM(contribution_pre_store)
        - CASE WHEN is_night THEN 16 * 56 * 2300 ELSE 0 END) / COUNT(*)
           AS contribution_per_order
FROM econ GROUP BY is_night;
```

**Q7 — Hyderabad most negative (−₹52.14/night order)**
Each city has 4 night stores × 56 nights × ₹2,300 = ₹5,15,200 of night store cost.
Bengaluru −₹1.77, Mumbai −₹9.41, Gurugram −₹50.65, Hyderabad −₹52.14.
```sql
WITH econ AS (
    SELECT d.city_clean,
           0.22 * (d.gmv - d.discount) + d.delivery_fee
             - c.rider_cost_per_order - 7 AS contribution_pre_store
    FROM delivered d
    JOIN cost_rider_by_hour c ON c.hour = d.hour_ist
    WHERE d.since_launch AND d.is_night
)
SELECT city_clean, COUNT(*) AS night_orders,
       (SUM(contribution_pre_store) - 4 * 56 * 2300) / COUNT(*)
           AS contribution_per_night_order
FROM econ GROUP BY city_clean ORDER BY contribution_per_night_order;
```

**Q8 — Night repeat rate 85.72%**
```sql
WITH per_customer AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM delivered WHERE since_launch AND is_night GROUP BY customer_id
)
SELECT COUNT(*) AS night_customers,
       SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS repeat_customers,
       100.0 * AVG(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS repeat_rate_pct
FROM per_customer;
```

**Q9 — Refund rate night 2.72% / day 1.81%**
```sql
SELECT is_night, SUM(gmv) AS gmv, SUM(refund_amount) AS refunds,
       100.0 * SUM(refund_amount) / SUM(gmv) AS refund_rate_pct
FROM delivered WHERE since_launch GROUP BY is_night;
```

**Q10 — Duplicate rows removed: 3,702**
Note: exact-duplicate removal finds only 1,133 of these. The rest are the same `order_id`
reappearing with a different city spelling and/or the same instant written in UTC vs IST,
so deduplication must be by `order_id`.
```sql
SELECT COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_rows_removed FROM orders_raw;
```

**Q11 — Raw UTC rows: 102,224** (all `legacy_pos` rows)
```sql
SELECT COUNT(*) AS utc_rows FROM orders_raw WHERE CAST(created_at AS VARCHAR) LIKE '%Z';
```

**Q12 — Free delivery 0.7467 vs control 0.6501 orders/user, lift +14.85%**
```sql
WITH assigned AS (
    SELECT experiment_group, COUNT(*) AS assigned_users
    FROM experiment_assignment GROUP BY experiment_group
),
night_orders AS (
    SELECT e.experiment_group, COUNT(*) AS night_orders
    FROM delivered d
    JOIN experiment_assignment e ON e.customer_id = d.customer_id
    WHERE d.since_launch AND d.is_night
    GROUP BY e.experiment_group
)
SELECT a.experiment_group, a.assigned_users, n.night_orders,
       1.0 * n.night_orders / a.assigned_users AS night_orders_per_assigned_user
FROM assigned a JOIN night_orders n USING (experiment_group);
-- lift = 0.7467 / 0.6501 - 1 = +14.85%
```
