-- =============================================================================
-- Zippto Night Owl — Day 1 Cleaning & Semantic Views (DuckDB SQL)
-- Follows all non-negotiable definitions in AGENTS.md
-- =============================================================================

-- 1. Raw source views
CREATE OR REPLACE VIEW raw_orders AS
SELECT *
FROM read_csv_auto(
    'data/raw/orders.csv',
    types = {'created_at': 'VARCHAR'}
);

CREATE OR REPLACE VIEW stores AS
SELECT *
FROM read_csv_auto('data/raw/stores.csv');

CREATE OR REPLACE VIEW customers AS
SELECT *
FROM read_csv_auto('data/raw/customers.csv');

CREATE OR REPLACE VIEW experiment_assignment AS
SELECT *
FROM read_csv_auto('data/raw/experiment_assignment.csv');

CREATE OR REPLACE VIEW cost_rider_by_hour AS
SELECT *
FROM read_csv_auto('data/raw/cost_rider_by_hour.csv');

-- 2. Standardise timestamps (UTC -> naive IST) and city names (13 variants -> 4 canonical)
CREATE OR REPLACE VIEW orders_standardized AS
SELECT
    order_id,
    customer_id,
    store_id,
    rider_id,
    city AS raw_city,
    CASE LOWER(TRIM(city))
        WHEN 'bangalore' THEN 'Bengaluru'
        WHEN 'blr' THEN 'Bengaluru'
        WHEN 'bengaluru' THEN 'Bengaluru'
        WHEN 'bombay' THEN 'Mumbai'
        WHEN 'mumbai' THEN 'Mumbai'
        WHEN 'gurgaon' THEN 'Gurugram'
        WHEN 'gurugram' THEN 'Gurugram'
        WHEN 'hyd' THEN 'Hyderabad'
        WHEN 'hyderabad' THEN 'Hyderabad'
        ELSE TRIM(city)
    END AS city,
    created_at AS raw_created_at,
    CASE
        WHEN source_system = 'legacy_pos'
            THEN CAST(REPLACE(REPLACE(created_at, 'T', ' '), 'Z', '') AS TIMESTAMP) + INTERVAL 330 MINUTE
        ELSE CAST(created_at AS TIMESTAMP)
    END AS created_at_ist,
    source_system,
    status,
    gmv,
    discount,
    delivery_fee,
    promo_code,
    promised_minutes,
    delivered_minutes,
    COALESCE(is_test, FALSE) AS is_test
FROM raw_orders;

-- 3. Deduplicate on order_id AFTER standardising timestamps and cities
CREATE OR REPLACE VIEW orders_dedup AS
SELECT * EXCLUDE (rn)
FROM (
    SELECT
        *,
        ROW_NUMBER() OVER (
            PARTITION BY order_id
            ORDER BY source_system ASC
        ) AS rn
    FROM orders_standardized
)
WHERE rn = 1;

-- 4. Aggregate negative refund rows by parent order_id BEFORE any date/hour filters
CREATE OR REPLACE VIEW refunds_by_order AS
SELECT
    REGEXP_REPLACE(order_id, '-R$', '') AS parent_order_id,
    SUM(gmv) AS refund_gmv,
    COUNT(*) AS refund_count
FROM orders_dedup
WHERE status = 'REFUNDED'
GROUP BY 1;

-- 5. Cleaned delivered orders (non-test) with refunds, store metadata, rider cost, and experiment arm
CREATE OR REPLACE VIEW cleaned_orders AS
SELECT
    o.order_id,
    o.customer_id,
    o.store_id,
    o.rider_id,
    o.raw_city,
    o.city,
    o.raw_created_at,
    o.created_at_ist,
    CAST(o.created_at_ist AS DATE) AS order_date,
    EXTRACT(HOUR FROM o.created_at_ist)::INTEGER AS order_hour,
    o.source_system,
    o.status,
    o.gmv,
    o.discount,
    o.delivery_fee,
    o.promo_code,
    o.promised_minutes,
    o.delivered_minutes,
    o.is_test,
    (EXTRACT(HOUR FROM o.created_at_ist) BETWEEN 0 AND 3) AS is_night,
    (o.created_at_ist >= TIMESTAMP '2026-09-28 00:00:00') AS since_launch,
    FLOOR(DATEDIFF('day', DATE '2026-08-03', CAST(o.created_at_ist AS DATE)) / 7)::INTEGER + 1 AS week_num,
    (o.delivered_minutes <= o.promised_minutes) AS is_on_time,
    COALESCE(r.refund_gmv, 0.0) AS refund_gmv,
    COALESCE(r.refund_count, 0)::INTEGER AS refund_count,
    (r.parent_order_id IS NOT NULL) AS has_refund,
    (o.gmv + COALESCE(r.refund_gmv, 0.0)) AS net_gmv,
    (0.22 * (o.gmv - o.discount) + o.delivery_fee) AS net_revenue,
    c.rider_cost_per_order,
    7.0 AS packaging_cost,
    (0.22 * (o.gmv - o.discount) + o.delivery_fee) - c.rider_cost_per_order - 7.0 AS var_cm,
    s.city AS store_city,
    s.night_enabled,
    e.experiment_group
FROM orders_dedup o
LEFT JOIN refunds_by_order r
    ON o.order_id = r.parent_order_id
LEFT JOIN stores s
    ON o.store_id = s.store_id
LEFT JOIN cost_rider_by_hour c
    ON EXTRACT(HOUR FROM o.created_at_ist)::INTEGER = c.hour
LEFT JOIN experiment_assignment e
    ON o.customer_id = e.customer_id
WHERE o.status = 'DELIVERED'
  AND o.is_test = FALSE;

-- 6. Cross-joined grid of 16 night-enabled stores x 56 nights (28 Sep - 22 Nov 2026) = 896 store-nights
CREATE OR REPLACE VIEW store_nights_grid AS
WITH dates AS (
    SELECT CAST(d.generate_series AS DATE) AS night_date
    FROM GENERATE_SERIES(DATE '2026-09-28', DATE '2026-11-22', INTERVAL 1 DAY) AS d
),
night_stores AS (
    SELECT store_id, city
    FROM stores
    WHERE night_enabled = TRUE
),
night_agg AS (
    SELECT
        store_id,
        order_date AS night_date,
        COUNT(*)::INTEGER AS order_count,
        SUM(gmv) AS gmv,
        SUM(refund_gmv) AS refund_gmv,
        SUM(net_gmv) AS net_gmv,
        SUM(net_revenue) AS net_revenue,
        SUM(rider_cost_per_order) AS rider_cost,
        SUM(packaging_cost) AS packaging_cost,
        SUM(var_cm) AS var_cm
    FROM cleaned_orders
    WHERE is_night = TRUE
      AND since_launch = TRUE
    GROUP BY store_id, order_date
)
SELECT
    ns.store_id,
    ns.city,
    d.night_date,
    COALESCE(na.order_count, 0)::INTEGER AS order_count,
    COALESCE(na.gmv, 0.0) AS gmv,
    COALESCE(na.refund_gmv, 0.0) AS refund_gmv,
    COALESCE(na.net_gmv, 0.0) AS net_gmv,
    COALESCE(na.net_revenue, 0.0) AS net_revenue,
    COALESCE(na.rider_cost, 0.0) AS rider_cost,
    COALESCE(na.packaging_cost, 0.0) AS packaging_cost,
    COALESCE(na.var_cm, 0.0) AS var_cm,
    2300.0 AS fixed_night_cost,
    COALESCE(na.var_cm, 0.0) - 2300.0 AS net_cm
FROM night_stores ns
CROSS JOIN dates d
LEFT JOIN night_agg na
    ON ns.store_id = na.store_id
   AND d.night_date = na.night_date
ORDER BY ns.store_id, d.night_date;
