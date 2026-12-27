# System Architecture — NIGHT OWL

**Project:** NIGHT OWL — Night Operations Intelligence & Profitability Decision Engine  
**Target Environment:** Windows 11 Local Workstation (`Python 3.12.4`, `OpenJDK 17.0.18+8`, `PySpark 4.1.4`, `PostgreSQL 18.3`, `Streamlit 1.69.0`, `Power BI Desktop 2.161.851.0`)

---

## 1. End-to-End Medallion Data Flow

```
  [data/raw/] (Immutable CSV & JSON)
       │
       ▼  PySpark 4.1.4 (Local Mode, Explicit Schemas, Arrow-enabled)
  ┌──────────────────────────────────────────────────────────┐
  │ BRONZE LAYER (staging / data/raw ingestion metadata)     │
  │  • raw_orders (340,249 rows, original strings preserved) │
  │  • ingestion_batch_id, ingested_at_ist, source_file      │
  └──────────────────────────────────────────────────────────┘
       │  1. Audit & parse UTC (legacy_pos) vs IST (app)
       │  2. Standardize city names (trim + lowercase mapping)
       │  3. Deterministic deduplication (exact + cross-system)
       │  4. Isolate QA test rows (is_test = True -> audit)
       │  5. Validate FKs, financial bounds, link refunds (-R)
       ▼
  ┌──────────────────────────────────────────────────────────┐
  │ SILVER LAYER (data/processed/*.parquet + PostgreSQL)     │
  │  • clean_orders (325,642 non-test unique: DELIVERED+CANC)│
  │  • refunds (10,005 unique linked to original order_id)   │
  │  • customers (42,000), stores (28), riders (240)         │
  │  • experiment_assignments (42,000)                       │
  │  • etl_audit_log & etl_exceptions (full lineage)         │
  └──────────────────────────────────────────────────────────┘
       │  1. Derive IST hour, [00:00, 04:00) night flag, week
       │  2. Join hourly rider costs & cost_sheet parameters
       │  3. Cross-join 16 night-enabled stores × 56 nights
       │  4. Compute unit economics & experiment ITT aggregates
       ▼
  ┌──────────────────────────────────────────────────────────┐
  │ GOLD LAYER (data/gold/*.parquet + PostgreSQL analytics)  │
  │  • analytics.order_profitability                         │
  │  • analytics.store_night_economics (896 store-nights)    │
  │  • analytics.city_profitability                          │
  │  • analytics.hourly_profitability                        │
  │  • analytics.customer_metrics                            │
  │  • analytics.experiment_results                          │
  └──────────────────────────────────────────────────────────┘
       │
       ├──► PostgreSQL `reporting.*` Views (Direct Source of Truth)
       │         ├──► Power BI Desktop (6-Page CFO Dashboard)
       │         └──► SQL Validation & Reproducibility Suite
       └──► Streamlit 7-Page Decision Engine (`streamlit_app/` + `ui/`)
                 ├── Executive Overview & KPIs
                 ├── Hourly Operations Intelligence
                 ├── City & Store Performance
                 ├── Customer & Experiment Intelligence
                 ├── Interactive Scenario Simulator
                 ├── Evidence-Based Recommendations & Audit
                 └── Grounded AI Analyst (9 Read-Only Tools)
```

---

## 2. Technology Choices & Version Compatibility Matrix

| Component | Selected Version | Justification |
|---|---|---|
| **Python** | `3.12.4` | Installed system runtime; officially supported by Spark 4.1+ and Streamlit 1.69+. |
| **Java JDK** | `17.0.18+8` (Temurin) | Required JVM baseline for Spark 4.x (`JAVA_HOME` configured); LTS stability. |
| **PySpark** | `4.1.4` | Stable Spark 4.1 maintenance release with full Python 3.12 + Java 17 support, ANSI SQL defaults, Arrow optimization, and `spark.driver.host=127.0.0.1` for Windows hostnames containing underscores. |
| **Pandas / PyArrow** | `2.3.3` / `>=18.0.0` | Meets Spark 4.1 minimum (`>=2.2.0`) while avoiding Pandas 3.0 default-CoW/StringDtype breaking changes across connectors. |
| **PostgreSQL** | `18.3` | Running local RDBMS server (`postgresql-x64-18`), provides normalized schemas, constraints, indexes, and reporting views. |
| **PgJDBC Driver** | `42.7.15` | Official JDBC 4.2 driver supporting Java 17 and PostgreSQL 18 protocol/catalogs. |
| **SQLAlchemy / psycopg** | `2.0.48` / `3.3.11` | Modern SQLAlchemy 2.0 `engine.begin()` transaction semantics + `psycopg` v3 binary driver (`COPY` / parameterized execution). |
| **Streamlit / Plotly** | `1.69.0` / `6.5.2` | Multi-page `st.navigation`/`st.Page` architecture with responsive interactive Plotly visuals. |
| **Power BI Desktop** | `2.161.851.0` | Built-in Npgsql ADO.NET support connects directly to PostgreSQL `reporting.*` views. |

---

## 3. PostgreSQL Schema Design

- **`raw`**: `raw_orders` preserving every raw CSV row, original string timestamp, raw city spelling, and ingestion batch metadata.
- **`staging`**: `etl_audit_log`, `etl_exceptions` capturing row counts, removal reasons, and validation results per run.
- **`analytics`**: Normalized core tables (`customers`, `stores`, `riders`, `experiment_assignments`, `clean_orders`, `refunds`, `hourly_rider_costs`, `business_cost_config`) plus Gold tables (`order_profitability`, `store_night_economics`, `city_profitability`, `hourly_profitability`, `customer_metrics`, `experiment_results`).
- **`reporting`**: Read-only SQL views (`v_executive_kpis`, `v_hourly_night_operations`, `v_city_performance`, `v_store_night_utilization`, `v_customer_cohort_summary`, `v_experiment_itt`, `v_unit_economics_waterfall`, `v_daily_night_vs_day_trends`) consumed by both Power BI and Streamlit.
