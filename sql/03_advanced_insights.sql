-- =============================================================================
-- 03_advanced_insights.sql
-- Hourly Night Profitability, Store Utilization, Customer Overlap, Experiment Economics
-- =============================================================================

-- A. Hourly Night Breakdown (00:00-03:59 IST)
SELECT
    hour_ist,
    SUM(delivered_orders) AS delivered_orders,
    ROUND(SUM(gross_gmv), 2) AS gross_gmv,
    ROUND(SUM(discounts), 2) AS discounts,
    ROUND(SUM(delivery_fees), 2) AS delivery_fees,
    ROUND(SUM(net_revenue), 2) AS net_revenue,
    ROUND(SUM(rider_cost), 2) AS rider_cost,
    ROUND(SUM(packaging_cost), 2) AS packaging_cost,
    ROUND(SUM(variable_contribution), 2) AS variable_contribution,
    ROUND(SUM(variable_contribution) / SUM(delivered_orders), 2) AS variable_contrib_per_order,
    ROUND(SUM(allocated_night_store_cost), 2) AS allocated_night_store_cost,
    ROUND(SUM(total_contribution), 2) AS total_contribution_allocated,
    ROUND(SUM(total_contribution) / SUM(delivered_orders), 2) AS total_contrib_per_order_allocated,
    ROUND(SUM(on_time_orders) * 100.0 / SUM(delivered_orders), 2) AS on_time_pct
FROM analytics.hourly_profitability
WHERE is_night = TRUE
GROUP BY hour_ist
ORDER BY hour_ist;

-- B. Store-Level Night Performance & Break-even Utilization
SELECT
    store_id,
    city,
    COUNT(*) AS active_nights,
    COUNT(*) FILTER (WHERE is_zero_order_store_night) AS zero_order_nights,
    SUM(night_orders) AS total_night_orders,
    ROUND(AVG(night_orders), 2) AS avg_orders_per_night,
    MIN(night_orders) AS min_orders_per_night,
    MAX(night_orders) AS max_orders_per_night,
    ROUND(SUM(net_revenue), 2) AS net_revenue,
    ROUND(SUM(variable_contribution), 2) AS variable_contribution,
    ROUND(SUM(variable_contribution) / NULLIF(SUM(night_orders), 0), 2) AS var_contrib_per_order,
    ROUND(SUM(night_store_fixed_cost), 2) AS night_store_fixed_cost,
    ROUND(SUM(total_contribution), 2) AS total_contribution,
    ROUND(SUM(total_contribution) / NULLIF(SUM(night_orders), 0), 2) AS net_contrib_per_order
FROM analytics.store_night_economics
GROUP BY store_id, city
ORDER BY total_contribution ASC;

-- C. Customer Segmentation & Repeat Quality (Night vs Day Overlap)
SELECT
    customer_segment,
    COUNT(*) AS customers,
    ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 2) AS customer_share_pct,
    SUM(night_orders_since_launch) AS night_orders,
    SUM(day_orders_since_launch) AS day_orders,
    ROUND(AVG(pre_launch_orders), 2) AS avg_pre_launch_orders,
    ROUND(SUM(night_gmv_since_launch), 2) AS night_gmv,
    ROUND(SUM(night_variable_contribution), 2) AS night_variable_contribution
FROM analytics.customer_metrics
GROUP BY customer_segment
ORDER BY customers DESC;

-- D. Experiment Economics: Control vs Free Delivery (Revenue & Variable Contribution Impact)
SELECT
    ea.experiment_group,
    COUNT(DISTINCT ea.customer_id) AS assigned_users,
    COUNT(op.order_id) AS night_orders,
    ROUND(AVG(op.gmv), 2) AS avg_gmv_per_order,
    ROUND(AVG(op.delivery_fee), 2) AS avg_delivery_fee,
    ROUND(AVG(op.variable_contribution), 2) AS avg_var_contrib_per_order,
    ROUND(SUM(op.variable_contribution), 2) AS total_var_contrib,
    ROUND(SUM(COALESCE(op.variable_contribution, 0)) / COUNT(DISTINCT ea.customer_id), 2) AS var_contrib_per_assigned_user,
    ROUND(SUM(COALESCE(op.total_contribution, 0)) / COUNT(DISTINCT ea.customer_id), 2) AS allocated_contrib_per_assigned_user
FROM analytics.experiment_assignments ea
LEFT JOIN analytics.order_profitability op
    ON ea.customer_id = op.customer_id
    AND op.since_launch = TRUE
    AND op.is_night = TRUE
GROUP BY ea.experiment_group
ORDER BY ea.experiment_group DESC;

-- E. Weekly Night Operations Trend (Weeks 9 to 16)
SELECT
    week_number,
    MIN(order_date_ist) AS week_start_date,
    COUNT(*) FILTER (WHERE is_night = TRUE) AS night_orders,
    COUNT(*) FILTER (WHERE is_night = FALSE) AS day_orders,
    ROUND(COUNT(*) FILTER (WHERE is_night = TRUE) * 100.0 / COUNT(*), 2) AS night_share_pct,
    ROUND(SUM(variable_contribution) FILTER (WHERE is_night = TRUE), 2) AS night_var_contrib,
    ROUND(SUM(total_contribution) FILTER (WHERE is_night = TRUE), 2) AS night_total_contrib
FROM analytics.order_profitability
WHERE since_launch = TRUE
GROUP BY week_number
ORDER BY week_number;
