# NIGHT OWL — Night Operations Intelligence & Profitability Decision Engine

Production-grade **PySpark + PostgreSQL + Streamlit + Power BI** business intelligence and unit-economics decision platform built for the **Ziptto Night Owl** hackathon (`zippto_night_owl_v1.1`).

NIGHT OWL evaluates whether late-night grocery delivery (`00:00–04:00 IST`) is economically sustainable across four cities (**Bengaluru**, **Mumbai**, **Gurugram**, **Hyderabad**), answers all 12 mandatory analytical questions in SQL & PySpark, and equips leadership with an interactive scenario simulator and CFO turnaround plan.

---

## Executive Snapshot (Verified Analytical Findings)

- **Scale & Data Integrity:** `340,249` raw order rows (`30.04%` UTC `legacy_pos`, `69.96%` IST `app`) → `3,702` duplicates removed (`0` post-normalization conflicts) → `900` QA test orders isolated → **`325,642` clean non-test orders** (`316,981` `DELIVERED`, `8,661` `CANCELLED`) + **`10,005` refunds** linked cleanly (`0` orphan FKs).
- **Night Economics (Since Launch `2026-09-28`, `29,343` Night Orders / `16.89%` Share):**
  - Night orders earn **`+₹48.71/order` variable contribution**, but `₹2,060,800` in night dark-store fixed costs (`16` night stores × `56` nights × `₹2,300/night`) result in **`-₹631,513.43` total night contribution** (**`-₹21.52/order`**) vs **`+₹14,030,313.76` (`+₹97.17/order`)** during Day hours.
  - **City Asymmetry:** **Hyderabad** (`-₹52.14/order`) and **Gurugram** (`-₹50.65/order`) drive **`83.8%`** of night losses, while Bengaluru store `SBEN01` is already net profitable (`+₹636.62` net contribution at `46.21` orders/night).
  - **Habit & Experiment Paradox:** Night customer repeat rate (`≥ 2` orders) is **`85.72%`**. The `free_delivery` ITT experiment (`42,000` assigned users) lifted night orders/user by **`+14.86%`** (`0.7467` vs `0.6501`, Welch `t = 6.39`, `p = 1.66e-10`) without day cannibalization (`p = 0.275`), yet eroded **`-₹255,349`** in variable contribution (`₹27.82` vs `₹40.30/user`) and produced **`33.31%`** negative-margin orders when stacked with promos.
- **Full Reports:** See [reports/cfo_memo.md](reports/cfo_memo.md), [reports/business_findings.md](reports/business_findings.md), and [reports/data_quality_report.md](reports/data_quality_report.md).

---

## Application Preview (Streamlit Decision Engine)

| Executive Overview | Scenario Simulator |
|---|---|
| ![Executive Overview](screenshots/01_executive_overview.png) | ![Scenario Simulator](screenshots/05_scenario_simulator.png) |

| Hourly Operations | City & Store Performance |
|---|---|
| ![Hourly Operations](screenshots/02_hourly_operations.png) | ![City & Store Performance](screenshots/03_city_performance.png) |

| Customers & Experiment | Recommendations & Audit |
|---|---|
| ![Customers & Experiment](screenshots/04_customer_experiment.png) | ![Recommendations & Audit](screenshots/06_recommendations_audit.png) |

---

## Architecture & Data Flow

```text
  [data/raw/*.csv, cost_sheet.json] (Private source data — not committed)
       │
       ▼  PySpark 4.1.4 (Explicit schemas, UTC->IST, city map, dedup, refund linkage)
  ┌──────────────────────────────────────────────────────────────────────┐
  │ BRONZE / SILVER LAYER (data/processed/*.parquet + PostgreSQL raw/staging) │
  │  • raw.raw_orders, staging.etl_audit_log, staging.etl_exceptions     │
  │  • analytics.clean_orders, analytics.refunds, normalized dimensions  │
  └──────────────────────────────────────────────────────────────────────┘
       │  Night [00:00, 04:00) IST, hourly rider costs, 16x56 zero-safe store-nights
       ▼
  ┌──────────────────────────────────────────────────────────────────────┐
  │ GOLD LAYER (data/gold/*.parquet + PostgreSQL analytics & reporting)  │
  │  • order_profitability, store_night_economics, city/hourly rollups   │
  │  • customer_metrics, experiment_results + 8 reporting.v_* SQL views  │
  └──────────────────────────────────────────────────────────────────────┘
       │
       ├──► PostgreSQL `reporting.*` Views ──► Power BI Desktop (6-page CFO pack)
       └──► Streamlit Multi-Page Decision Engine (`streamlit_app/`)
```

Detailed documentation: [docs/architecture.md](docs/architecture.md) · [docs/data_dictionary.md](docs/data_dictionary.md) · [docs/methodology.md](docs/methodology.md) · [docs/assumptions.md](docs/assumptions.md)

---

## Technology Stack (Pinned Versions)

| Layer | Technology | Pinned Version | Purpose |
|---|---|---|---|
| **Language** | Python | `3.12.4` | Runtime across PySpark, tests, and Streamlit |
| **JVM Runtime** | Eclipse Temurin JDK | `17.0.18+8` | LTS JVM required by Apache Spark 4.x |
| **ETL Engine** | PySpark (Local Mode) | `4.1.4` | Schema-enforced Bronze/Silver/Gold Parquet pipeline |
| **Warehouse** | PostgreSQL | `18.3` | Normalized `raw`, `staging`, `analytics`, `reporting` schemas |
| **DB Connectors** | SQLAlchemy / psycopg / PgJDBC | `2.0.48` / `3.3.11` / `42.7.15` | Transactional DDL & high-speed `COPY FROM STDIN` bulk loads |
| **Decision App** | Streamlit + Plotly | `1.69.0` + `6.5.2` | 6-page interactive BI & Scenario Simulator (`st.navigation`) |
| **BI Dashboard** | Power BI Desktop | `2.161.851.0` | CFO pack consuming `reporting.*` views with explicit DAX |
| **Testing & Stats** | pytest + SciPy / Statsmodels | `8.3.5` / `1.15.2` / `0.14.4` | 12 automated cleaning, financial, SQL & parity checks |

---

## Repository Structure

```text
zippto-night-owl/
├── config/             # Env-based settings & structured logger setup
├── data/               # Raw (user-supplied, gitignored), processed/, gold/ skeletons
├── docs/               # Architecture, data dictionary, methodology, assumptions
├── jars/               # Drop postgresql-42.7.15.jar here if using JDBC features
├── notebooks/          # Exploratory, data quality & advanced analysis notebooks
├── powerbi/            # 6-page Power BI setup guide, DAX library & view mapping
├── reports/            # Executive CFO memo, business findings, QA audit report
├── screenshots/        # Verified screenshots across all 6 Streamlit pages
├── sql/                # 01_data_validation.sql .. 04_reporting_views.sql
├── src/
│   ├── ingestion/      # Schema-enforced Bronze CSV/JSON loaders
│   ├── cleaning/       # Deduplication, UTC->IST timestamps, city map, refund linkage
│   ├── transformations/# Feature engineering, unit economics, store-nights, ITT
│   ├── database/       # DDL schema, migrations, SQLAlchemy & psycopg COPY loader
│   ├── analytics/      # 12 mandatory questions, hourly/city/store/customer/ITT & validation
│   ├── insights/       # Automated discovery, recommendations & grounded brief helper
│   └── utils/          # Constants & Spark session helpers
├── streamlit_app/      # Modular st.navigation app + views/ + components/ + services/
├── tests/              # Automated pytest unit, financial, SQL & parity test suite
├── .env.example        # Safe configuration template (no credentials committed)
├── .gitignore          # Excludes secrets, raw data, Parquet outputs, venv & logs
├── pytest.ini
├── requirements.txt
└── run_pipeline.py     # Idempotent Bronze -> Silver -> Gold -> PostgreSQL entrypoint
```

---

## Local Setup & Execution Commands

### 1. Prerequisites
- Python `3.12+` and Java JDK `17` (`JAVA_HOME` configured)
- PostgreSQL `16+` / `18` running locally (optional if running `--skip-db` for Parquet outputs only)
- Source dataset files from `zippto_night_owl_v1.1.zip` placed locally under `data/raw/` *(raw customer/order datasets are intentionally excluded from this public repository — see [data/README.md](data/README.md))*

### 2. Virtual Environment & Environment Variables
```powershell
git clone https://github.com/<YOUR_GITHUB_USERNAME>/zippto-night-owl.git
cd zippto-night-owl

python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

Copy-Item .env.example .env
# Edit .env and set PG_HOST, PG_PORT, PG_DATABASE, PG_USER, PG_PASSWORD, and JAVA_HOME
```

### 3. Run the Idempotent ETL Pipeline
```powershell
# Full Bronze -> Silver -> Gold -> PostgreSQL warehouse + reporting views
.\.venv\Scripts\python.exe run_pipeline.py

# Or run PySpark Bronze/Silver/Gold Parquet generation only (no PostgreSQL required)
.\.venv\Scripts\python.exe run_pipeline.py --skip-db
```

### 4. Validate Cross-Engine Parity & Automated Tests
```powershell
# Compare PostgreSQL reporting views vs Spark Gold Parquet across all 12 questions
.\.venv\Scripts\python.exe src\analytics\validate_metrics.py

# Run complete unit, financial, and integration test suite
.\.venv\Scripts\pytest.exe -v
```

### 5. Launch Streamlit Decision Engine & Power BI
```powershell
# Start interactive Streamlit web application on http://localhost:8501
.\.venv\Scripts\streamlit.exe run streamlit_app/app.py
```
For the **6-page Power BI CFO Dashboard**, open Power BI Desktop, connect to PostgreSQL (`reporting.*` views deployed by [sql/04_reporting_views.sql](sql/04_reporting_views.sql)), and follow the DAX measures guide in [powerbi/README.md](powerbi/README.md).
