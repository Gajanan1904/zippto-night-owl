# Data Directory Layout

This directory implements the three-tier medallion storage architecture while keeping original source files immutable:

- `raw/`: Unmodified source files from `zippto_night_owl_v1.1.zip` (`orders.csv`, `customers.csv`, `stores.csv`, `riders.csv`, `experiment_assignment.csv`, `cost_sheet.json`, `cost_rider_by_hour.csv`, `README.md`, `questions.md`). Never overwritten by the pipeline.
- `processed/` (Silver): Cleaned, standardized, and validated Parquet datasets (`orders_clean`, `refunds_clean`, `customers`, `stores`, `riders`, `experiment_assignment`, `etl_audit_log`, `etl_exceptions`).
- `gold/` (Gold): Business-ready analytical Parquet tables (`order_profitability`, `store_night_economics`, `city_profitability`, `hourly_profitability`, `customer_metrics`, `experiment_results`).
