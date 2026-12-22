-- =============================================================================
-- Zippto Night Owl — The 12 Business Questions (DuckDB SQL)
-- Executed directly against views defined in sql/01_cleaning_views.sql
-- =============================================================================

-- Q1
SELECT COUNT(*) AS delivered_orders_all_16_weeks
FROM cleaned_orders;

-- Q2
SELECT
    city,
    COUNT(*) AS orders,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(refund_gmv), 2) AS refund_gmv,
    ROUND(SUM(net_gmv), 2) AS net_gmv,
    RANK() OVER (ORDER BY SUM(net_gmv) DESC)::INTEGER AS gmv_rank
FROM cleaned_orders
WHERE since_launch = TRUE
GROUP BY city
ORDER BY net_gmv DESC;

-- Q3
SELECT
    COUNT(*) AS total_orders_since_launch,
    SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_orders_since_launch,
    ROUND(100.0 * SUM(CASE WHEN is_night THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_order_share_pct
FROM cleaned_orders
WHERE since_launch = TRUE;

-- Q4
SELECT
    CASE WHEN is_night THEN 'night' ELSE 'day' END AS daypart,
    COUNT(*) AS orders,
    ROUND(AVG(gmv), 2) AS avg_order_value_gmv
FROM cleaned_orders
WHERE since_launch = TRUE
GROUP BY 1
ORDER BY 1 DESC;

-- Q5
SELECT
    CASE WHEN is_night THEN 'night' ELSE 'day' END AS daypart,
    COUNT(*) AS orders,
    SUM(CASE WHEN is_on_time THEN 1 ELSE 0 END) AS on_time_orders,
    ROUND(100.0 * SUM(CASE WHEN is_on_time THEN 1 ELSE 0 END) / COUNT(*), 2) AS on_time_pct
FROM cleaned_orders
WHERE since_launch = TRUE
GROUP BY 1
ORDER BY 1 DESC;

-- Q6
WITH night_fixed AS (
    SELECT
        COUNT(*) AS store_nights,
        SUM(fixed_night_cost) AS total_fixed_night_cost
    FROM store_nights_grid
),
daypart_agg AS (
    SELECT
        CASE WHEN is_night THEN 'night' ELSE 'day' END AS daypart,
        COUNT(*) AS orders,
        SUM(var_cm) AS total_var_cm
    FROM cleaned_orders
    WHERE since_launch = TRUE
    GROUP BY 1
)
SELECT
    d.daypart,
    d.orders,
    ROUND(d.total_var_cm, 2) AS total_var_cm,
    ROUND(CASE WHEN d.daypart = 'night' THEN nf.total_fixed_night_cost ELSE 0.0 END, 2) AS fixed_night_cost,
    ROUND(d.total_var_cm - CASE WHEN d.daypart = 'night' THEN nf.total_fixed_night_cost ELSE 0.0 END, 2) AS total_cm,
    ROUND((d.total_var_cm - CASE WHEN d.daypart = 'night' THEN nf.total_fixed_night_cost ELSE 0.0 END) / d.orders, 2) AS cm_per_order
FROM daypart_agg d
CROSS JOIN night_fixed nf
ORDER BY d.daypart DESC;

-- Q7
WITH city_fixed AS (
    SELECT
        city,
        COUNT(*) AS store_nights,
        SUM(fixed_night_cost) AS fixed_night_cost
    FROM store_nights_grid
    GROUP BY city
),
city_orders AS (
    SELECT
        city,
        COUNT(*) AS night_orders,
        SUM(var_cm) AS var_cm
    FROM cleaned_orders
    WHERE since_launch = TRUE
      AND is_night = TRUE
    GROUP BY city
)
SELECT
    o.city,
    o.night_orders,
    f.store_nights,
    ROUND(o.var_cm, 2) AS total_var_cm,
    ROUND(f.fixed_night_cost, 2) AS fixed_night_cost,
    ROUND(o.var_cm - f.fixed_night_cost, 2) AS total_night_cm,
    ROUND((o.var_cm - f.fixed_night_cost) / o.night_orders, 2) AS cm_per_night_order
FROM city_orders o
JOIN city_fixed f
    ON o.city = f.city
ORDER BY cm_per_night_order ASC;

-- Q8
WITH cust_night AS (
    SELECT
        customer_id,
        COUNT(*) AS night_orders
    FROM cleaned_orders
    WHERE since_launch = TRUE
      AND is_night = TRUE
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS night_customers,
    SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS repeat_night_customers,
    ROUND(100.0 * SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_repeat_rate_pct
FROM cust_night;

-- Q9
SELECT
    CASE WHEN is_night THEN 'night' ELSE 'day' END AS daypart,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(-refund_gmv), 2) AS refunded_gmv,
    ROUND(100.0 * SUM(-refund_gmv) / SUM(gmv), 2) AS refund_rate_pct
FROM cleaned_orders
WHERE since_launch = TRUE
GROUP BY 1
ORDER BY 1 DESC;

-- Q10
SELECT
    (SELECT COUNT(*) FROM raw_orders) - (SELECT COUNT(*) FROM orders_dedup) AS duplicate_rows_removed;

-- Q11
SELECT COUNT(*) AS utc_raw_rows
FROM raw_orders
WHERE source_system = 'legacy_pos';

-- Q12
WITH assigned AS (
    SELECT
        experiment_group,
        COUNT(DISTINCT customer_id) AS assigned_users
    FROM experiment_assignment
    GROUP BY experiment_group
),
orders_by_group AS (
    SELECT
        experiment_group,
        COUNT(*) AS night_orders
    FROM cleaned_orders
    WHERE since_launch = TRUE
      AND is_night = TRUE
      AND experiment_group IS NOT NULL
    GROUP BY experiment_group
),
rates AS (
    SELECT
        a.experiment_group,
        a.assigned_users,
        COALESCE(o.night_orders, 0) AS night_orders,
        COALESCE(o.night_orders, 0) * 1.0 / a.assigned_users AS night_orders_per_user
    FROM assigned a
    LEFT JOIN orders_by_group o
        ON a.experiment_group = o.experiment_group
)
SELECT
    experiment_group,
    assigned_users,
    night_orders,
    ROUND(night_orders_per_user, 6) AS night_orders_per_user,
    ROUND(
        100.0 * (
            MAX(CASE WHEN experiment_group = 'free_delivery' THEN night_orders_per_user END) OVER ()
            / MAX(CASE WHEN experiment_group = 'control' THEN night_orders_per_user END) OVER ()
            - 1.0
        ),
        2
    ) AS lift_pct
FROM rates
ORDER BY experiment_group DESC;
