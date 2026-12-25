-- =============================================================================
-- 04_reporting_views.sql
-- PostgreSQL Reporting Layer for Power BI Desktop & Streamlit Decision Engine
-- =============================================================================

CREATE OR REPLACE VIEW reporting.v_executive_kpis AS
WITH order_agg AS (
    SELECT
        day_part,
        is_night,
        COUNT(*) AS delivered_orders,
        COUNT(DISTINCT customer_id) AS unique_customers,
        ROUND(SUM(gmv), 2) AS gross_gmv,
        ROUND(SUM(refund_amount), 2) AS refunded_gmv,
        ROUND(SUM(net_gmv), 2) AS net_gmv,
        ROUND(SUM(discount), 2) AS total_discounts,
        ROUND(SUM(delivery_fee), 2) AS total_delivery_fees,
        ROUND(SUM(gross_margin_revenue), 2) AS gross_margin_revenue,
        ROUND(SUM(net_revenue), 2) AS net_revenue,
        ROUND(SUM(rider_cost), 2) AS rider_cost,
        ROUND(SUM(packaging_cost), 2) AS packaging_cost,
        ROUND(SUM(variable_contribution), 2) AS variable_contribution,
        COUNT(*) FILTER (WHERE is_on_time) AS on_time_orders,
        ROUND(AVG(gmv), 2) AS aov
    FROM analytics.order_profitability
    WHERE since_launch = TRUE
    GROUP BY day_part, is_night
),
fixed_agg AS (
    SELECT
        TRUE AS is_night,
        COUNT(*) AS store_nights,
        ROUND(SUM(night_store_fixed_cost), 2) AS night_store_fixed_cost
    FROM analytics.store_night_economics
)
SELECT
    o.day_part,
    o.is_night,
    o.delivered_orders,
    o.unique_customers,
    o.gross_gmv,
    o.refunded_gmv,
    o.net_gmv,
    o.total_discounts,
    o.total_delivery_fees,
    o.gross_margin_revenue,
    o.net_revenue,
    o.rider_cost,
    o.packaging_cost,
    o.variable_contribution,
    COALESCE(f.store_nights, 0) AS store_nights,
    COALESCE(f.night_store_fixed_cost, 0.00) AS night_store_fixed_cost,
    ROUND(o.variable_contribution - COALESCE(f.night_store_fixed_cost, 0.00), 2) AS total_contribution,
    ROUND((o.variable_contribution - COALESCE(f.night_store_fixed_cost, 0.00)) / o.delivered_orders, 2) AS contribution_per_order,
    o.aov,
    ROUND(o.on_time_orders * 100.0 / o.delivered_orders, 2) AS on_time_pct,
    ROUND(o.refunded_gmv * 100.0 / o.gross_gmv, 2) AS refund_rate_pct
FROM order_agg o
LEFT JOIN fixed_agg f ON o.is_night = f.is_night;

CREATE OR REPLACE VIEW reporting.v_hourly_night_operations AS
SELECT
    city,
    hour_ist,
    day_part,
    is_night,
    delivered_orders,
    gross_gmv,
    refund_amount,
    net_gmv,
    discounts,
    delivery_fees,
    net_revenue,
    rider_cost,
    packaging_cost,
    variable_contribution,
    allocated_night_store_cost,
    total_contribution,
    on_time_orders,
    variable_contribution_per_order,
    total_contribution_per_order,
    on_time_pct
FROM analytics.hourly_profitability;

CREATE OR REPLACE VIEW reporting.v_city_performance AS
SELECT
    city,
    day_part,
    is_night,
    delivered_orders,
    unique_customers,
    gross_gmv,
    refund_amount,
    net_gmv,
    discounts,
    delivery_fees,
    net_revenue,
    rider_cost,
    packaging_cost,
    variable_contribution,
    on_time_orders,
    aov,
    store_nights,
    night_store_fixed_cost,
    total_contribution,
    contribution_per_order,
    on_time_pct,
    refund_rate_pct
FROM analytics.city_profitability;

CREATE OR REPLACE VIEW reporting.v_store_night_utilization AS
SELECT
    store_id,
    night_date,
    city,
    night_orders,
    is_zero_order_store_night,
    gross_gmv,
    refund_amount,
    net_gmv,
    discounts,
    delivery_fees,
    net_revenue,
    rider_cost,
    packaging_cost,
    variable_contribution,
    on_time_orders,
    night_store_fixed_cost,
    total_contribution,
    contribution_per_order
FROM analytics.store_night_economics;

CREATE OR REPLACE VIEW reporting.v_customer_cohort_summary AS
SELECT
    city,
    experiment_group,
    customer_segment,
    COUNT(*) AS customer_count,
    COUNT(*) FILTER (WHERE is_night_active) AS night_active_customers,
    COUNT(*) FILTER (WHERE is_night_repeat) AS night_repeat_customers,
    SUM(night_orders_since_launch) AS night_orders,
    SUM(day_orders_since_launch) AS day_orders,
    ROUND(SUM(night_gmv_since_launch), 2) AS night_gmv,
    ROUND(SUM(night_variable_contribution), 2) AS night_variable_contribution,
    ROUND(SUM(night_allocated_contribution), 2) AS night_allocated_contribution
FROM analytics.customer_metrics
GROUP BY city, experiment_group, customer_segment;

CREATE OR REPLACE VIEW reporting.v_experiment_itt AS
WITH ctrl AS (
    SELECT night_orders_per_assigned_user, night_conversion_rate_pct
    FROM analytics.experiment_results
    WHERE experiment_group = 'control'
)
SELECT
    e.experiment_group,
    e.assigned_users,
    e.night_active_users,
    e.night_repeat_users,
    e.night_orders,
    e.night_gmv,
    e.night_variable_contribution,
    e.night_allocated_contribution,
    e.day_orders,
    e.night_orders_per_assigned_user,
    e.night_conversion_rate_pct,
    e.night_repeat_rate_among_active_pct,
    e.night_gmv_per_assigned_user,
    e.night_var_contrib_per_assigned_user,
    ROUND(
        (e.night_orders_per_assigned_user - c.night_orders_per_assigned_user)
        * 100.0 / NULLIF(c.night_orders_per_assigned_user, 0),
        2
    ) AS lift_orders_per_user_pct,
    ROUND(e.night_conversion_rate_pct - c.night_conversion_rate_pct, 2) AS diff_conversion_pp
FROM analytics.experiment_results e
CROSS JOIN ctrl c;

CREATE OR REPLACE VIEW reporting.v_unit_economics_waterfall AS
SELECT
    day_part,
    component_order,
    component_name,
    amount_inr
FROM (
    SELECT
        day_part,
        1 AS component_order,
        'Goods Margin (22% of GMV - Discount)' AS component_name,
        gross_margin_revenue AS amount_inr
    FROM reporting.v_executive_kpis
    UNION ALL
    SELECT
        day_part,
        2,
        'Delivery Fee Revenue',
        total_delivery_fees
    FROM reporting.v_executive_kpis
    UNION ALL
    SELECT
        day_part,
        3,
        'Rider Payout Cost',
        -rider_cost
    FROM reporting.v_executive_kpis
    UNION ALL
    SELECT
        day_part,
        4,
        'Packaging Cost',
        -packaging_cost
    FROM reporting.v_executive_kpis
    UNION ALL
    SELECT
        day_part,
        5,
        'Night Store Fixed Cost',
        -night_store_fixed_cost
    FROM reporting.v_executive_kpis
    UNION ALL
    SELECT
        day_part,
        6,
        'Total Contribution',
        total_contribution
    FROM reporting.v_executive_kpis
) wf
ORDER BY day_part DESC, component_order ASC;

CREATE OR REPLACE VIEW reporting.v_daily_night_vs_day_trends AS
SELECT
    order_date_ist,
    week_number,
    city_clean AS city,
    day_part,
    is_night,
    since_launch,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(refund_amount), 2) AS refunded_gmv,
    ROUND(SUM(net_gmv), 2) AS net_gmv,
    ROUND(SUM(discount), 2) AS discounts,
    ROUND(SUM(delivery_fee), 2) AS delivery_fees,
    ROUND(SUM(net_revenue), 2) AS net_revenue,
    ROUND(SUM(rider_cost), 2) AS rider_cost,
    ROUND(SUM(packaging_cost), 2) AS packaging_cost,
    ROUND(SUM(variable_contribution), 2) AS variable_contribution,
    ROUND(SUM(allocated_night_store_cost), 2) AS allocated_night_store_cost,
    ROUND(SUM(total_contribution), 2) AS total_contribution,
    COUNT(*) FILTER (WHERE is_on_time) AS on_time_orders
FROM analytics.order_profitability
GROUP BY order_date_ist, week_number, city_clean, day_part, is_night, since_launch;
