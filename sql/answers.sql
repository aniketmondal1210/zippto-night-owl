-- Zippto Night Owl: SQL for the 12 business questions
-- Dialect: DuckDB / standard SQL. Tables assumed loaded from the dataset CSVs:
--   orders_raw, customers, stores, experiment_assignment, cost_rider_by_hour
-- IMPORTANT: load orders.created_at as VARCHAR (e.g. DuckDB
--   read_csv_auto('orders.csv', types={'created_at': 'VARCHAR'})).
-- Letting the loader infer a timestamp type silently converts the mixed
-- UTC/IST strings and corrupts the night window. These queries were run in
-- DuckDB against the raw CSVs and reproduce every answer below exactly.
-- analysis.py produces the same answers in pandas and writes
-- outputs/cleaned_delivered_orders.csv.gz, which can be loaded as
-- cleaned_delivered_orders for the shorter queries at the bottom.

-- ---------------------------------------------------------------------------
-- Cleaning view
--  * placed_at_ist: app rows are naive IST; legacy_pos rows are UTC ('...Z')
--    and are shifted +5:30. This matters: taking UTC at face value would
--    misclassify the 00:00-04:00 IST night window for ~30% of rows.
--  * city_clean: TRIM first ('bengaluru ' / 'hyderabad ' carry a trailing
--    space), then map aliases (Bombay, Bangalore, BLR, Gurgaon, Hyd, lower-case).
--  * dedupe by order_id (duplicates may differ only in city spelling and/or
--    in timestamp representation of the same instant; exact-duplicate removal
--    alone finds only 1,133 of the 3,702 duplicate rows).
--  * test orders (is_test) removed after dedupe.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE VIEW orders_clean AS
WITH typed AS (
    SELECT *,
        CASE WHEN source_system = 'legacy_pos'
             THEN CAST(REPLACE(REPLACE(CAST(created_at AS VARCHAR), 'T', ' '), 'Z', '') AS TIMESTAMP)
                  + INTERVAL 5 HOUR + INTERVAL 30 MINUTE
             ELSE CAST(CAST(created_at AS VARCHAR) AS TIMESTAMP)
        END AS placed_at_ist,
        CASE LOWER(TRIM(city))
            WHEN 'bengaluru' THEN 'Bengaluru' WHEN 'bangalore' THEN 'Bengaluru'
            WHEN 'blr' THEN 'Bengaluru'
            WHEN 'mumbai' THEN 'Mumbai' WHEN 'bombay' THEN 'Mumbai'
            WHEN 'gurugram' THEN 'Gurugram' WHEN 'gurgaon' THEN 'Gurugram'
            WHEN 'hyderabad' THEN 'Hyderabad' WHEN 'hyd' THEN 'Hyderabad'
        END AS city_clean,
        ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY created_at) AS rn
    FROM orders_raw
)
SELECT * FROM typed WHERE rn = 1 AND is_test = FALSE;

-- Delivered orders with refunds linked back to the original order.
-- Refund rows have order_id = original || '-R', negative gmv, and a timestamp
-- 6 hours after the order, so they must NOT be classified by their own
-- timestamp/city/week; the join below attributes them to the original order.
CREATE OR REPLACE VIEW delivered AS
SELECT d.*,
       COALESCE(r.refund_amount, 0) AS refund_amount,
       d.gmv - COALESCE(r.refund_amount, 0) AS net_gmv,
       EXTRACT(HOUR FROM d.placed_at_ist) AS hour_ist,
       EXTRACT(HOUR FROM d.placed_at_ist) < 4 AS is_night,
       d.placed_at_ist >= TIMESTAMP '2026-09-28 00:00:00' AS since_launch
FROM orders_clean d
LEFT JOIN (
    SELECT REPLACE(order_id, '-R', '') AS base_order_id, SUM(-gmv) AS refund_amount
    FROM orders_clean WHERE status = 'REFUNDED' GROUP BY 1
) r ON r.base_order_id = d.order_id
WHERE d.status = 'DELIVERED';

-- Q1. Delivered orders after cleaning (all 16 weeks)  -> 316,981
SELECT COUNT(*) AS delivered_orders_clean FROM delivered;

-- Q2. Net GMV by city since launch, ranked
--     Bengaluru 32,123,771.74; Mumbai 29,164,027.49;
--     Gurugram 17,017,372.66; Hyderabad 16,815,852.52
SELECT city_clean, COUNT(*) AS orders, SUM(gmv) AS gmv,
       SUM(refund_amount) AS refunds, SUM(net_gmv) AS net_gmv
FROM delivered WHERE since_launch
GROUP BY city_clean ORDER BY net_gmv DESC;

-- Q3. Share of orders since launch that are night orders  -> 16.89%
SELECT 100.0 * AVG(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_share_pct,
       SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_orders, COUNT(*) AS total_orders
FROM delivered WHERE since_launch;

-- Q4. AOV (GMV): night Rs475.08, day Rs575.30
SELECT is_night, COUNT(*) AS orders, AVG(gmv) AS aov
FROM delivered WHERE since_launch GROUP BY is_night;

-- Q5. On-time %: night 80.31%, day 66.58%
SELECT is_night, 100.0 * AVG(CASE WHEN delivered_minutes <= promised_minutes
                                 THEN 1 ELSE 0 END) AS on_time_pct
FROM delivered WHERE since_launch GROUP BY is_night;

-- Q6. Contribution margin per order: night -Rs21.52, day +Rs97.17
--     Net revenue = 0.22*(GMV - discount) + delivery_fee.
--     Night store cost = 16 night-enabled stores x 56 nights x Rs2,300
--     = Rs2,060,800, including store-nights with no orders (in this data
--     every one of the 896 store-nights had orders, min 10, so the
--     'including empty store-nights' clause changes nothing numerically --
--     but the cost is charged for all 896 regardless).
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

-- Q7. Most negative contribution per night order by city -> Hyderabad (-Rs52.14)
--     (Bengaluru -1.77, Mumbai -9.41, Gurugram -50.65; each city has
--      4 night stores x 56 nights x Rs2,300 = Rs515,200 of store cost.)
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

-- Q8. Night repeat rate -> 85.72% (7,687 of 8,968 night customers ordered 2+)
WITH per_customer AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM delivered WHERE since_launch AND is_night GROUP BY customer_id
)
SELECT COUNT(*) AS night_customers,
       SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS repeat_customers,
       100.0 * AVG(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS repeat_rate_pct
FROM per_customer;

-- Q9. Refund rate (refunded GMV / GMV): night 2.72%, day 1.81%
SELECT is_night, SUM(gmv) AS gmv, SUM(refund_amount) AS refunds,
       100.0 * SUM(refund_amount) / SUM(gmv) AS refund_rate_pct
FROM delivered WHERE since_launch GROUP BY is_night;

-- Q10. Duplicate order rows removed -> 3,702
SELECT COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_rows_removed FROM orders_raw;

-- Q11. Raw rows with UTC timestamps -> 102,224
SELECT COUNT(*) AS utc_rows FROM orders_raw WHERE CAST(created_at AS VARCHAR) LIKE '%Z';
-- equivalent: SELECT COUNT(*) FROM orders_raw WHERE source_system = 'legacy_pos';

-- Q12. Experiment: night orders per assigned user since launch
--      free_delivery 0.7467, control 0.6501, lift +14.85%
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
