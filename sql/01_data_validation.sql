-- =============================================================================
-- 01_data_validation.sql
-- Data quality, lineage reconciliation, and integrity checks
-- =============================================================================

-- 1. Pipeline audit log (latest batch)
SELECT stage_name, source_table, original_row_count, processed_row_count,
       removed_row_count, removal_reason, validation_result, recorded_at_ist
FROM staging.etl_audit_log
ORDER BY audit_id;

-- 2. Exception report summary (should be 0 fatal exceptions on clean dataset)
SELECT exception_type, COUNT(*) AS exception_count
FROM staging.etl_exceptions
GROUP BY exception_type
ORDER BY exception_count DESC;

-- 3. Row-count reconciliation: raw -> unique -> non-test -> delivered/cancelled/refunded
SELECT
    (SELECT COUNT(*) FROM raw.raw_orders) AS raw_orders_total,
    (SELECT COUNT(DISTINCT order_id) FROM raw.raw_orders) AS raw_distinct_order_ids,
    (SELECT COUNT(*) FROM analytics.clean_orders) AS clean_non_test_orders_deliv_plus_canc,
    (SELECT COUNT(*) FROM analytics.clean_orders WHERE status = 'DELIVERED') AS clean_delivered_orders,
    (SELECT COUNT(*) FROM analytics.clean_orders WHERE status = 'CANCELLED') AS clean_cancelled_orders,
    (SELECT COUNT(*) FROM analytics.refunds) AS clean_refunds;

-- 4. City standardization & foreign-key consistency check
SELECT
    COUNT(*) FILTER (WHERE c.city_clean NOT IN ('Bengaluru', 'Mumbai', 'Gurugram', 'Hyderabad')) AS invalid_cities,
    COUNT(*) FILTER (WHERE c.city_clean <> cu.city) AS customer_city_mismatches,
    COUNT(*) FILTER (WHERE c.city_clean <> st.city) AS store_city_mismatches,
    COUNT(*) FILTER (WHERE c.city_clean <> rd.city) AS rider_city_mismatches
FROM analytics.clean_orders c
JOIN analytics.customers cu ON c.customer_id = cu.customer_id
JOIN analytics.stores st ON c.store_id = st.store_id
JOIN analytics.riders rd ON c.rider_id = rd.rider_id;

-- 5. Boundary timestamp check: exactly 00:00:00 IST vs 04:00:00 IST
SELECT order_id, source_system, created_at_raw, created_at_ist, hour_ist, is_night, since_launch
FROM analytics.clean_orders
WHERE TO_CHAR(created_at_ist, 'HH24:MI:SS') IN ('00:00:00', '04:00:00')
ORDER BY created_at_ist;

-- 6. Zero-order vs active store-nights completeness check (16 night stores * 56 nights = 896)
SELECT
    COUNT(*) AS total_store_nights,
    COUNT(*) FILTER (WHERE is_zero_order_store_night) AS zero_order_store_nights,
    SUM(night_store_fixed_cost) AS total_night_store_fixed_cost_inr
FROM analytics.store_night_economics;
