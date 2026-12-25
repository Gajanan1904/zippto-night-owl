-- =============================================================================
-- NIGHT OWL PostgreSQL Analytical Warehouse Schema
-- Compatible with PostgreSQL 18+
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS raw;
CREATE SCHEMA IF NOT EXISTS staging;
CREATE SCHEMA IF NOT EXISTS analytics;
CREATE SCHEMA IF NOT EXISTS reporting;

-- -----------------------------------------------------------------------------
-- 1. BRONZE / RAW LAYER
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS raw.raw_orders (
    raw_row_seq          BIGINT PRIMARY KEY,
    order_id             VARCHAR(32) NOT NULL,
    customer_id          VARCHAR(32) NOT NULL,
    store_id             VARCHAR(16) NOT NULL,
    rider_id             VARCHAR(16) NOT NULL,
    city                 VARCHAR(64) NOT NULL,
    created_at           VARCHAR(64) NOT NULL,
    source_system        VARCHAR(32) NOT NULL,
    status               VARCHAR(32) NOT NULL,
    gmv                  NUMERIC(12, 2) NOT NULL,
    discount             NUMERIC(12, 2) NOT NULL,
    delivery_fee         NUMERIC(12, 2) NOT NULL,
    promo_code           VARCHAR(32),
    promised_minutes     INTEGER NOT NULL,
    delivered_minutes    NUMERIC(8, 2),
    is_test              BOOLEAN NOT NULL,
    is_utc_source        BOOLEAN NOT NULL,
    ingestion_batch_id   VARCHAR(64) NOT NULL,
    source_file          VARCHAR(64) NOT NULL,
    ingested_at_ist      TIMESTAMP NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_raw_orders_order_id ON raw.raw_orders (order_id);
CREATE INDEX IF NOT EXISTS idx_raw_orders_source_sys ON raw.raw_orders (source_system);

-- -----------------------------------------------------------------------------
-- 2. STAGING / AUDIT & EXCEPTION LAYER
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS staging.etl_audit_log (
    audit_id             SERIAL PRIMARY KEY,
    batch_id             VARCHAR(64) NOT NULL,
    stage_name           VARCHAR(64) NOT NULL,
    source_table         VARCHAR(64) NOT NULL,
    original_row_count   INTEGER NOT NULL,
    processed_row_count  INTEGER NOT NULL,
    removed_row_count    INTEGER NOT NULL,
    removal_reason       TEXT NOT NULL,
    validation_result    VARCHAR(32) NOT NULL,
    recorded_at_ist      TIMESTAMP NOT NULL
);

CREATE TABLE IF NOT EXISTS staging.etl_exceptions (
    exception_id         SERIAL PRIMARY KEY,
    batch_id             VARCHAR(64) NOT NULL,
    record_id            VARCHAR(64) NOT NULL,
    exception_type       VARCHAR(64) NOT NULL,
    details              TEXT NOT NULL,
    recorded_at_ist      TIMESTAMP NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_etl_exceptions_type ON staging.etl_exceptions (exception_type);

-- -----------------------------------------------------------------------------
-- 3. ANALYTICS DIMENSIONS & CONFIG
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS analytics.customers (
    customer_id          VARCHAR(32) PRIMARY KEY,
    city                 VARCHAR(32) NOT NULL,
    signup_date          DATE NOT NULL
);

CREATE TABLE IF NOT EXISTS analytics.stores (
    store_id             VARCHAR(16) PRIMARY KEY,
    city                 VARCHAR(32) NOT NULL,
    night_enabled        BOOLEAN NOT NULL
);

CREATE TABLE IF NOT EXISTS analytics.riders (
    rider_id             VARCHAR(16) PRIMARY KEY,
    city                 VARCHAR(32) NOT NULL
);

CREATE TABLE IF NOT EXISTS analytics.experiment_assignments (
    customer_id          VARCHAR(32) PRIMARY KEY REFERENCES analytics.customers(customer_id),
    experiment_group     VARCHAR(32) NOT NULL CHECK (experiment_group IN ('free_delivery', 'control')),
    assigned_at          DATE NOT NULL
);

CREATE TABLE IF NOT EXISTS analytics.hourly_rider_costs (
    hour                 INTEGER PRIMARY KEY CHECK (hour BETWEEN 0 AND 23),
    rider_cost_per_order NUMERIC(10, 2) NOT NULL CHECK (rider_cost_per_order >= 0)
);

CREATE TABLE IF NOT EXISTS analytics.business_cost_config (
    config_key           VARCHAR(64) PRIMARY KEY,
    config_value         NUMERIC(14, 4) NOT NULL,
    notes                TEXT
);

-- -----------------------------------------------------------------------------
-- 4. SILVER CLEAN TRANSACTIONS & REFUNDS
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS analytics.clean_orders (
    order_id                VARCHAR(32) PRIMARY KEY,
    customer_id             VARCHAR(32) NOT NULL REFERENCES analytics.customers(customer_id),
    store_id                VARCHAR(16) NOT NULL REFERENCES analytics.stores(store_id),
    rider_id                VARCHAR(16) NOT NULL REFERENCES analytics.riders(rider_id),
    city_raw                VARCHAR(64) NOT NULL,
    city_clean              VARCHAR(32) NOT NULL,
    created_at_raw          VARCHAR(64) NOT NULL,
    created_at_ist          TIMESTAMP NOT NULL,
    created_at_utc          TIMESTAMPTZ NOT NULL,
    is_utc_source           BOOLEAN NOT NULL,
    source_system           VARCHAR(32) NOT NULL,
    status                  VARCHAR(32) NOT NULL CHECK (status IN ('DELIVERED', 'CANCELLED')),
    gmv                     NUMERIC(12, 2) NOT NULL CHECK (gmv > 0),
    discount                NUMERIC(12, 2) NOT NULL CHECK (discount >= 0),
    delivery_fee            NUMERIC(12, 2) NOT NULL CHECK (delivery_fee >= 0),
    promo_code              VARCHAR(32),
    promised_minutes        INTEGER NOT NULL CHECK (promised_minutes > 0),
    delivered_minutes       INTEGER,
    is_test                 BOOLEAN NOT NULL CHECK (is_test = FALSE),
    order_date_ist          DATE NOT NULL,
    hour_ist                INTEGER NOT NULL CHECK (hour_ist BETWEEN 0 AND 23),
    is_night                BOOLEAN NOT NULL,
    day_part                VARCHAR(16) NOT NULL CHECK (day_part IN ('Night', 'Day')),
    since_launch            BOOLEAN NOT NULL,
    week_number             INTEGER NOT NULL,
    day_of_week             VARCHAR(8) NOT NULL,
    is_on_time              BOOLEAN,
    delivery_delay_minutes  NUMERIC(8, 2)
);

CREATE INDEX IF NOT EXISTS idx_clean_orders_launch_night ON analytics.clean_orders (since_launch, is_night, status);
CREATE INDEX IF NOT EXISTS idx_clean_orders_city_date ON analytics.clean_orders (city_clean, order_date_ist);
CREATE INDEX IF NOT EXISTS idx_clean_orders_customer ON analytics.clean_orders (customer_id);
CREATE INDEX IF NOT EXISTS idx_clean_orders_store_date ON analytics.clean_orders (store_id, order_date_ist);

CREATE TABLE IF NOT EXISTS analytics.refunds (
    refund_order_id          VARCHAR(32) PRIMARY KEY,
    original_order_id        VARCHAR(32) NOT NULL REFERENCES analytics.clean_orders(order_id),
    refund_customer_id       VARCHAR(32) NOT NULL REFERENCES analytics.customers(customer_id),
    refund_city              VARCHAR(32) NOT NULL,
    refund_created_at_ist    TIMESTAMP NOT NULL,
    refund_source_system     VARCHAR(32) NOT NULL,
    refund_gmv_raw           NUMERIC(12, 2) NOT NULL CHECK (refund_gmv_raw < 0),
    refund_amount            NUMERIC(12, 2) NOT NULL CHECK (refund_amount > 0),
    original_city            VARCHAR(32) NOT NULL,
    original_created_at_ist  TIMESTAMP NOT NULL,
    original_status          VARCHAR(32) NOT NULL,
    original_gmv             NUMERIC(12, 2) NOT NULL,
    original_hour_ist        INTEGER NOT NULL CHECK (original_hour_ist BETWEEN 0 AND 23),
    original_is_night        BOOLEAN NOT NULL,
    original_since_launch    BOOLEAN NOT NULL,
    is_full_refund           BOOLEAN NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_refunds_orig_order ON analytics.refunds (original_order_id);
CREATE INDEX IF NOT EXISTS idx_refunds_orig_scope ON analytics.refunds (original_since_launch, original_is_night, original_city);

-- -----------------------------------------------------------------------------
-- 5. GOLD ANALYTICAL TABLES
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS analytics.order_profitability (
    order_id                           VARCHAR(32) PRIMARY KEY REFERENCES analytics.clean_orders(order_id),
    customer_id                        VARCHAR(32) NOT NULL REFERENCES analytics.customers(customer_id),
    store_id                           VARCHAR(16) NOT NULL REFERENCES analytics.stores(store_id),
    rider_id                           VARCHAR(16) NOT NULL REFERENCES analytics.riders(rider_id),
    city_clean                         VARCHAR(32) NOT NULL,
    created_at_ist                     TIMESTAMP NOT NULL,
    order_date_ist                     DATE NOT NULL,
    hour_ist                           INTEGER NOT NULL REFERENCES analytics.hourly_rider_costs(hour),
    is_night                           BOOLEAN NOT NULL,
    day_part                           VARCHAR(16) NOT NULL,
    since_launch                       BOOLEAN NOT NULL,
    week_number                        INTEGER NOT NULL,
    day_of_week                        VARCHAR(8) NOT NULL,
    promo_code                         VARCHAR(32),
    promised_minutes                   INTEGER NOT NULL,
    delivered_minutes                  INTEGER NOT NULL,
    is_on_time                         BOOLEAN NOT NULL,
    delivery_delay_minutes             NUMERIC(8, 2) NOT NULL,
    night_enabled                      BOOLEAN NOT NULL,
    gmv                                NUMERIC(12, 2) NOT NULL,
    discount                           NUMERIC(12, 2) NOT NULL,
    delivery_fee                       NUMERIC(12, 2) NOT NULL,
    refund_amount                      NUMERIC(12, 2) NOT NULL,
    is_refunded                        BOOLEAN NOT NULL,
    net_gmv                            NUMERIC(12, 2) NOT NULL,
    net_goods_after_discount           NUMERIC(12, 2) NOT NULL,
    gross_margin_revenue               NUMERIC(14, 4) NOT NULL,
    net_revenue                        NUMERIC(14, 4) NOT NULL,
    rider_cost                         NUMERIC(10, 2) NOT NULL,
    packaging_cost                     NUMERIC(10, 2) NOT NULL,
    variable_contribution              NUMERIC(14, 4) NOT NULL,
    store_night_order_count            INTEGER,
    allocated_night_store_cost         NUMERIC(14, 4) NOT NULL,
    total_contribution                 NUMERIC(14, 4) NOT NULL,
    refund_adjusted_net_revenue        NUMERIC(14, 4) NOT NULL,
    refund_adjusted_total_contribution NUMERIC(14, 4) NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_order_prof_scope ON analytics.order_profitability (since_launch, is_night, city_clean, hour_ist);
CREATE INDEX IF NOT EXISTS idx_order_prof_cust ON analytics.order_profitability (customer_id);
CREATE INDEX IF NOT EXISTS idx_order_prof_store_date ON analytics.order_profitability (store_id, order_date_ist);

CREATE TABLE IF NOT EXISTS analytics.store_night_economics (
    store_id                   VARCHAR(16) NOT NULL REFERENCES analytics.stores(store_id),
    night_date                 DATE NOT NULL,
    city                       VARCHAR(32) NOT NULL,
    night_orders               INTEGER NOT NULL,
    is_zero_order_store_night  BOOLEAN NOT NULL,
    gross_gmv                  NUMERIC(14, 2) NOT NULL,
    refund_amount              NUMERIC(14, 2) NOT NULL,
    net_gmv                    NUMERIC(14, 2) NOT NULL,
    discounts                  NUMERIC(14, 2) NOT NULL,
    delivery_fees              NUMERIC(14, 2) NOT NULL,
    net_revenue                NUMERIC(14, 2) NOT NULL,
    rider_cost                 NUMERIC(14, 2) NOT NULL,
    packaging_cost             NUMERIC(14, 2) NOT NULL,
    variable_contribution      NUMERIC(14, 2) NOT NULL,
    on_time_orders             INTEGER NOT NULL,
    night_store_fixed_cost     NUMERIC(12, 2) NOT NULL,
    total_contribution         NUMERIC(14, 2) NOT NULL,
    contribution_per_order     NUMERIC(12, 2),
    PRIMARY KEY (store_id, night_date)
);

CREATE TABLE IF NOT EXISTS analytics.city_profitability (
    city                       VARCHAR(32) NOT NULL,
    day_part                   VARCHAR(16) NOT NULL,
    is_night                   BOOLEAN NOT NULL,
    delivered_orders           INTEGER NOT NULL,
    unique_customers           INTEGER NOT NULL,
    gross_gmv                  NUMERIC(14, 2) NOT NULL,
    refund_amount              NUMERIC(14, 2) NOT NULL,
    net_gmv                    NUMERIC(14, 2) NOT NULL,
    discounts                  NUMERIC(14, 2) NOT NULL,
    delivery_fees              NUMERIC(14, 2) NOT NULL,
    net_revenue                NUMERIC(14, 2) NOT NULL,
    rider_cost                 NUMERIC(14, 2) NOT NULL,
    packaging_cost             NUMERIC(14, 2) NOT NULL,
    variable_contribution      NUMERIC(14, 2) NOT NULL,
    on_time_orders             INTEGER NOT NULL,
    aov                        NUMERIC(12, 2) NOT NULL,
    store_nights               INTEGER NOT NULL,
    night_store_fixed_cost     NUMERIC(14, 2) NOT NULL,
    total_contribution         NUMERIC(14, 2) NOT NULL,
    contribution_per_order     NUMERIC(12, 2) NOT NULL,
    on_time_pct                NUMERIC(6, 2) NOT NULL,
    refund_rate_pct            NUMERIC(6, 2) NOT NULL,
    PRIMARY KEY (city, day_part)
);

CREATE TABLE IF NOT EXISTS analytics.hourly_profitability (
    city                              VARCHAR(32) NOT NULL,
    hour_ist                          INTEGER NOT NULL,
    day_part                          VARCHAR(16) NOT NULL,
    is_night                          BOOLEAN NOT NULL,
    delivered_orders                  INTEGER NOT NULL,
    gross_gmv                         NUMERIC(14, 2) NOT NULL,
    refund_amount                     NUMERIC(14, 2) NOT NULL,
    net_gmv                           NUMERIC(14, 2) NOT NULL,
    discounts                         NUMERIC(14, 2) NOT NULL,
    delivery_fees                     NUMERIC(14, 2) NOT NULL,
    net_revenue                       NUMERIC(14, 2) NOT NULL,
    rider_cost                        NUMERIC(14, 2) NOT NULL,
    packaging_cost                    NUMERIC(14, 2) NOT NULL,
    variable_contribution             NUMERIC(14, 2) NOT NULL,
    allocated_night_store_cost        NUMERIC(14, 2) NOT NULL,
    total_contribution                NUMERIC(14, 2) NOT NULL,
    on_time_orders                    INTEGER NOT NULL,
    variable_contribution_per_order   NUMERIC(12, 2) NOT NULL,
    total_contribution_per_order      NUMERIC(12, 2) NOT NULL,
    on_time_pct                       NUMERIC(6, 2) NOT NULL,
    PRIMARY KEY (city, hour_ist)
);

CREATE TABLE IF NOT EXISTS analytics.customer_metrics (
    customer_id                  VARCHAR(32) PRIMARY KEY REFERENCES analytics.customers(customer_id),
    city                         VARCHAR(32) NOT NULL,
    signup_date                  DATE NOT NULL,
    experiment_group             VARCHAR(32) NOT NULL,
    assigned_at                  DATE NOT NULL,
    total_orders_16w             INTEGER NOT NULL,
    since_launch_orders          INTEGER NOT NULL,
    night_orders_since_launch    INTEGER NOT NULL,
    day_orders_since_launch      INTEGER NOT NULL,
    pre_launch_orders            INTEGER NOT NULL,
    night_gmv_since_launch       NUMERIC(14, 2) NOT NULL,
    night_variable_contribution  NUMERIC(14, 2) NOT NULL,
    night_allocated_contribution NUMERIC(14, 2) NOT NULL,
    total_gmv_16w                NUMERIC(14, 2) NOT NULL,
    is_night_active              BOOLEAN NOT NULL,
    is_night_repeat              BOOLEAN NOT NULL,
    customer_segment             VARCHAR(32) NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_cust_metrics_exp ON analytics.customer_metrics (experiment_group, is_night_active, is_night_repeat);
CREATE INDEX IF NOT EXISTS idx_cust_metrics_city ON analytics.customer_metrics (city, customer_segment);

CREATE TABLE IF NOT EXISTS analytics.experiment_results (
    experiment_group                    VARCHAR(32) PRIMARY KEY,
    assigned_users                      INTEGER NOT NULL,
    night_active_users                  INTEGER NOT NULL,
    night_repeat_users                  INTEGER NOT NULL,
    night_orders                        INTEGER NOT NULL,
    night_gmv                           NUMERIC(14, 2) NOT NULL,
    night_variable_contribution         NUMERIC(14, 2) NOT NULL,
    night_allocated_contribution        NUMERIC(14, 2) NOT NULL,
    day_orders                          INTEGER NOT NULL,
    night_orders_per_assigned_user      NUMERIC(12, 6) NOT NULL,
    night_conversion_rate_pct           NUMERIC(8, 4) NOT NULL,
    night_repeat_rate_among_active_pct  NUMERIC(8, 4) NOT NULL,
    night_gmv_per_assigned_user         NUMERIC(12, 4) NOT NULL,
    night_var_contrib_per_assigned_user NUMERIC(12, 4) NOT NULL
);
