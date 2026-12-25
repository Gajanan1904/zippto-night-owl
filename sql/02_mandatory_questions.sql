-- =============================================================================
-- 02_mandatory_questions.sql
-- Twelve Mandatory Business Questions (PostgreSQL Authoritative Queries)
-- =============================================================================

-- Q1: Total delivered orders after cleaning across all 16 weeks
SELECT
    COUNT(*) AS q1_total_delivered_orders
FROM analytics.clean_orders
WHERE status = 'DELIVERED';

-- Q2: Net GMV (GMV minus refunds) by city since launch, ranked descending
WITH city_orders AS (
    SELECT
        city_clean AS city,
        COUNT(*) AS delivered_orders,
        ROUND(SUM(gmv), 2) AS gross_gmv
    FROM analytics.clean_orders
    WHERE status = 'DELIVERED'
      AND since_launch = TRUE
    GROUP BY city_clean
),
city_refunds AS (
    SELECT
        original_city AS city,
        COUNT(*) AS refund_count,
        ROUND(SUM(refund_amount), 2) AS refunded_gmv
    FROM analytics.refunds
    WHERE original_since_launch = TRUE
    GROUP BY original_city
)
SELECT
    RANK() OVER (ORDER BY (o.gross_gmv - COALESCE(r.refunded_gmv, 0)) DESC) AS city_rank,
    o.city,
    o.delivered_orders,
    o.gross_gmv,
    COALESCE(r.refunded_gmv, 0.00) AS refunded_gmv,
    ROUND(o.gross_gmv - COALESCE(r.refunded_gmv, 0.00), 2) AS net_gmv
FROM city_orders o
LEFT JOIN city_refunds r ON o.city = r.city
ORDER BY city_rank;

-- Q3: Night order share (% of delivered orders since launch placed 00:00-04:00 IST)
SELECT
    COUNT(*) FILTER (WHERE is_night = TRUE) AS night_orders,
    COUNT(*) FILTER (WHERE is_night = FALSE) AS day_orders,
    COUNT(*) AS total_orders_since_launch,
    ROUND(COUNT(*) FILTER (WHERE is_night = TRUE) * 100.0 / COUNT(*), 4) AS night_order_share_pct
FROM analytics.clean_orders
WHERE status = 'DELIVERED'
  AND since_launch = TRUE;

-- Q4: Average order value (GMV) of night and day orders since launch
SELECT
    day_part,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS total_gmv,
    ROUND(AVG(gmv), 2) AS average_order_value_gmv
FROM analytics.clean_orders
WHERE status = 'DELIVERED'
  AND since_launch = TRUE
GROUP BY day_part
ORDER BY day_part DESC;

-- Q5: On-time delivery % (delivered_minutes <= promised_minutes) for night vs day since launch
SELECT
    day_part,
    COUNT(*) AS delivered_orders,
    COUNT(*) FILTER (WHERE is_on_time = TRUE) AS on_time_orders,
    ROUND(COUNT(*) FILTER (WHERE is_on_time = TRUE) * 100.0 / COUNT(*), 2) AS on_time_pct
FROM analytics.clean_orders
WHERE status = 'DELIVERED'
  AND since_launch = TRUE
GROUP BY day_part
ORDER BY day_part DESC;

-- Q6: Contribution margin per order for night and day orders since launch
-- (includes fixed night store cost across ALL store-nights including zero-order store-nights)
WITH order_economics AS (
    SELECT
        day_part,
        is_night,
        COUNT(*) AS delivered_orders,
        ROUND(SUM(gmv), 2) AS gross_gmv,
        ROUND(SUM(discount), 2) AS total_discounts,
        ROUND(SUM(delivery_fee), 2) AS total_delivery_fees,
        ROUND(SUM(net_revenue), 2) AS net_revenue,
        ROUND(SUM(rider_cost), 2) AS rider_cost,
        ROUND(SUM(packaging_cost), 2) AS packaging_cost,
        ROUND(SUM(variable_contribution), 2) AS variable_contribution
    FROM analytics.order_profitability
    WHERE since_launch = TRUE
    GROUP BY day_part, is_night
),
night_fixed AS (
    SELECT
        TRUE AS is_night,
        COUNT(*) AS total_store_nights,
        COUNT(*) FILTER (WHERE is_zero_order_store_night) AS zero_order_store_nights,
        ROUND(SUM(night_store_fixed_cost), 2) AS night_store_fixed_cost
    FROM analytics.store_night_economics
)
SELECT
    o.day_part,
    o.delivered_orders,
    o.net_revenue,
    o.rider_cost,
    o.packaging_cost,
    COALESCE(nf.total_store_nights, 0) AS store_nights_included,
    COALESCE(nf.zero_order_store_nights, 0) AS zero_order_store_nights,
    COALESCE(nf.night_store_fixed_cost, 0.00) AS night_store_fixed_cost,
    ROUND(o.variable_contribution - COALESCE(nf.night_store_fixed_cost, 0.00), 2) AS total_contribution,
    ROUND((o.variable_contribution - COALESCE(nf.night_store_fixed_cost, 0.00)) / o.delivered_orders, 2) AS contribution_per_order
FROM order_economics o
LEFT JOIN night_fixed nf ON o.is_night = nf.is_night
ORDER BY o.day_part DESC;

-- Q7: Worst city for night contribution margin per order (all cities ranked)
SELECT
    RANK() OVER (ORDER BY contribution_per_order ASC) AS worst_rank,
    city,
    delivered_orders,
    store_nights,
    net_revenue,
    rider_cost,
    packaging_cost,
    night_store_fixed_cost,
    total_contribution,
    contribution_per_order
FROM analytics.city_profitability
WHERE is_night = TRUE
ORDER BY contribution_per_order ASC;

-- Q8: Night repeat rate (% of customers with >=1 night order since launch who placed >=2)
WITH night_cust AS (
    SELECT
        customer_id,
        COUNT(*) AS night_orders
    FROM analytics.clean_orders
    WHERE status = 'DELIVERED'
      AND since_launch = TRUE
      AND is_night = TRUE
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS night_active_customers,
    COUNT(*) FILTER (WHERE night_orders >= 2) AS night_repeat_customers,
    ROUND(COUNT(*) FILTER (WHERE night_orders >= 2) * 100.0 / COUNT(*), 2) AS night_repeat_rate_pct
FROM night_cust;

-- Q9: Refund rate (refunded GMV as % of GMV) for night and day orders since launch
WITH ord_gmv AS (
    SELECT
        day_part,
        is_night,
        ROUND(SUM(gmv), 2) AS gross_gmv
    FROM analytics.clean_orders
    WHERE status = 'DELIVERED'
      AND since_launch = TRUE
    GROUP BY day_part, is_night
),
ref_gmv AS (
    SELECT
        original_is_night AS is_night,
        COUNT(*) AS refunded_orders,
        ROUND(SUM(refund_amount), 2) AS refunded_gmv
    FROM analytics.refunds
    WHERE original_since_launch = TRUE
    GROUP BY original_is_night
)
SELECT
    o.day_part,
    o.gross_gmv,
    COALESCE(r.refunded_orders, 0) AS refunded_orders,
    COALESCE(r.refunded_gmv, 0.00) AS refunded_gmv,
    ROUND(COALESCE(r.refunded_gmv, 0.00) * 100.0 / o.gross_gmv, 2) AS refund_rate_pct
FROM ord_gmv o
LEFT JOIN ref_gmv r ON o.is_night = r.is_night
ORDER BY o.day_part DESC;

-- Q10: Exact duplicate order rows removed (with identical vs conflicting breakdown)
SELECT
    stage_name,
    original_row_count,
    processed_row_count,
    removed_row_count,
    removal_reason,
    validation_result
FROM staging.etl_audit_log
WHERE stage_name LIKE 'deduplication%'
ORDER BY audit_id;

-- Q11: Raw order rows stamped in UTC
SELECT
    COUNT(*) AS total_raw_rows,
    COUNT(*) FILTER (WHERE is_utc_source = TRUE) AS raw_utc_rows,
    COUNT(*) FILTER (WHERE source_system = 'legacy_pos') AS legacy_pos_rows,
    COUNT(*) FILTER (WHERE created_at LIKE '%Z') AS z_suffix_rows,
    ROUND(COUNT(*) FILTER (WHERE is_utc_source = TRUE) * 100.0 / COUNT(*), 2) AS utc_share_pct
FROM raw.raw_orders;

-- Q12: Free-delivery experiment ITT analysis (all assigned users in denominator)
WITH user_night_orders AS (
    SELECT
        ea.customer_id,
        ea.experiment_group,
        COUNT(co.order_id) AS night_orders
    FROM analytics.experiment_assignments ea
    LEFT JOIN analytics.clean_orders co
        ON ea.customer_id = co.customer_id
        AND co.status = 'DELIVERED'
        AND co.since_launch = TRUE
        AND co.is_night = TRUE
    GROUP BY ea.customer_id, ea.experiment_group
),
group_summary AS (
    SELECT
        experiment_group,
        COUNT(*) AS assigned_users,
        COUNT(*) FILTER (WHERE night_orders >= 1) AS active_night_users,
        SUM(night_orders) AS night_orders_since_launch,
        ROUND(SUM(night_orders)::NUMERIC / COUNT(*), 6) AS night_orders_per_assigned_user
    FROM user_night_orders
    GROUP BY experiment_group
)
SELECT
    g.*,
    ROUND(
        (g.night_orders_per_assigned_user - ctrl.night_orders_per_assigned_user)
        * 100.0 / ctrl.night_orders_per_assigned_user,
        2
    ) AS pct_lift_vs_control
FROM group_summary g
CROSS JOIN (
    SELECT night_orders_per_assigned_user
    FROM group_summary
    WHERE experiment_group = 'control'
) ctrl
ORDER BY g.experiment_group DESC;
