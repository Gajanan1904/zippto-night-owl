# NIGHT OWL — Night Operations Intelligence & Profitability Decision Engine

Production-grade **PySpark + PostgreSQL (Neon Cloud) + Streamlit + Power BI** business intelligence and unit-economics decision platform built for the **Ziptto Night Owl** hackathon (`zippto_night_owl_v1.1`).

- **Live Deployed App:** https://zippto-night-nightowl-analytics.streamlit.app
- **Public Repository:** https://github.com/Gajanan1904/zippto-night-owl
- **Project Report (PDF):** [reports/NIGHT_OWL_Project_Report.pdf](reports/NIGHT_OWL_Project_Report.pdf)

NIGHT OWL evaluates whether late-night grocery delivery (`00:00–04:00 IST`) is economically sustainable across four cities (**Bengaluru**, **Mumbai**, **Gurugram**, **Hyderabad**), answers all 12 mandatory analytical questions in SQL & PySpark, and equips leadership with an interactive scenario simulator and CFO turnaround plan.

---

## Executive Snapshot (Verified Analytical Findings)

- **Scale & Data Integrity:** `340,249` raw order rows (`30.04%` UTC `legacy_pos`, `69.96%` IST `app`) → `3,702` duplicates removed (`0` post-normalization conflicts) → `900` QA test orders isolated → **`325,642` clean non-test orders** (`316,981` `DELIVERED`, `8,661` `CANCELLED`) + **`10,005` refunds** linked cleanly (`0` orphan FKs).
- **Night Economics (Since Launch `2026-09-28`, `29,343` Night Orders / `16.89%` Share):**
  - Night orders earn **`+₹48.71/order` variable contribution**, but `₹2,060,800` in night dark-store fixed costs (`16` night stores × `56` nights × `₹2,300/night`) produce **`-₹631,513.43` total night contribution** (**`-₹21.52/order`**) vs **`+₹14,030,313.76` (`+₹97.17/order`)** during Day hours.
  - **City Asymmetry:** **Hyderabad** (`-₹52.14/order`) and **Gurugram** (`-₹50.65/order`) drive **`83.8%`** of night losses, while Bengaluru store `SBEN01` is already net profitable (`+₹636.62` net contribution at `46.21` orders/night).
  - **Habit & Experiment Paradox:** Night customer repeat rate (`≥ 2` orders) is **`85.72%`**. The `free_delivery` ITT experiment (`42,000` assigned users) lifted night orders/user by **`+14.86%`** (`0.7467` vs `0.6501`, Welch `t = 6.39`, `p = 1.66e-10`) with no statistically significant difference in day orders (`+0.0326`, Welch `p = 0.275`, 95% CI `[-0.0260, +0.0912]`, 80%-power MDE `±0.0838` or `±2.45%`; non-significance does not rule out small cannibalization), yet eroded **`-₹255,349`** in variable contribution (`₹27.82` vs `₹40.30/user`) and produced **`33.31%`** negative-margin orders when stacked with promos.
  - **Turnaround Simulation (Modelled):** Combining a reinstated `₹25` delivery fee, consolidation from `16` to `12` night stores, and elimination of promo stacking flips 8-week modelled night contribution from `-₹631,513` to **`+₹315,263`** (`+₹10.74/order`, assuming observed demand retention).
- **Full Reports:** See [Project Report (PDF)](reports/NIGHT_OWL_Project_Report.pdf), [reports/cfo_memo.md](reports/cfo_memo.md), [reports/business_findings.md](reports/business_findings.md), and [reports/data_quality_report.md](reports/data_quality_report.md).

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

| NIGHT OWL AI Analyst (`gemini-helium`) | |
|---|---|
| ![AI Analyst](screenshots/07_ai_analyst.png) | |

---

## Architecture & Data Flow

```text
  [data/raw/*.csv, cost_sheet.json] (Private source data — excluded from Git)
       │
       ▼  PySpark 4.1.4 (Explicit schemas, UTC->IST, city map, dedup, refund linkage)
  ┌──────────────────────────────────────────────────────────────────────┐
  │ BRONZE / SILVER LAYER (data/processed/*.parquet + PG raw/staging)    │
  │  • raw.raw_orders, staging.etl_audit_log, staging.etl_exceptions     │
  │  • analytics.clean_orders, analytics.refunds, normalized dimensions  │
  └──────────────────────────────────────────────────────────────────────┘
       │  Night [00:00, 04:00) IST, hourly rider costs, 16x56 zero-safe store-nights
       ▼
  ┌──────────────────────────────────────────────────────────────────────┐
  │ GOLD LAYER (data/gold/*.parquet + PostgreSQL / Neon Warehouse)       │
  │  • order_profitability, store_night_economics, city/hourly rollups   │
  │  • customer_metrics, experiment_results + 8 reporting.v_* SQL views  │
  └──────────────────────────────────────────────────────────────────────┘
       │
       ├──► PostgreSQL `reporting.*` Views ──► Power BI Desktop (6-page CFO pack)
       └──► Streamlit 7-Page Decision Engine (`streamlit_app/`, `ui/`, Neon + Cloud ready)
```

Detailed documentation: [docs/architecture.md](docs/architecture.md) · [docs/data_dictionary.md](docs/data_dictionary.md) · [docs/methodology.md](docs/methodology.md) · [docs/assumptions.md](docs/assumptions.md)

---

## Technology Stack (Pinned Versions)

| Layer | Technology | Pinned Version | Purpose |
|---|---|---|---|
| **Language** | Python | `3.12.4` | Runtime across PySpark, tests, and Streamlit |
| **JVM Runtime** | Eclipse Temurin JDK | `17.0.18+8` | LTS JVM required locally for Apache Spark 4.x |
| **ETL Engine** | PySpark (Local Mode) | `4.1.4` | Schema-enforced Bronze/Silver/Gold Parquet pipeline (`requirements-etl.txt`) |
| **Warehouse** | PostgreSQL / Neon | `18.3` / `18.7` | Normalized `raw`, `staging`, `analytics`, `reporting` schemas (`sslmode=require`) |
| **DB Connectors** | SQLAlchemy / psycopg / PgJDBC | `2.0.48` / `3.3.11` / `42.7.15` | Transactional DDL, `COPY` migration & pooled `st.secrets`/env queries |
| **Decision App** | Streamlit + Plotly | `1.69.0` + `6.5.2` | 7-page interactive BI, Scenario Simulator & AI Analyst (`st.navigation`) |
| **BI Dashboard** | Power BI Desktop | `2.161.851.0` | CFO pack consuming `reporting.*` views with explicit DAX |
| **Testing & Stats** | pytest + SciPy / Statsmodels | `8.3.5` / `1.15.2` / `0.14.4` | Automated cleaning, financial, SQL & parity checks (`requirements-etl.txt`) |

---

## Repository Structure

```text
zippto-night-owl/
├── .github/workflows/  # CI workflow (hygiene, AST/PySpark-free UI & pytest)
├── .streamlit/         # Theme, headless server & telemetry settings (config.toml)
├── config/             # Env + Streamlit Cloud secrets settings & logger config
├── data/               # Raw (user-supplied, gitignored), processed/, gold/ skeletons
├── docs/               # Architecture, data dictionary, methodology, assumptions
├── jars/               # Place postgresql-42.7.15.jar here if running JDBC locally
├── notebooks/          # Exploratory, data quality & advanced analysis notebooks
├── powerbi/            # 6-page Power BI setup guide, DAX library & view mapping
├── reports/            # Project Report (PDF), CFO memo, business findings, QA audit report
├── screenshots/        # Verified screenshots across all 7 Streamlit pages (1440×900)
├── scripts/            # Static hygiene, UI-import, icon, notebook & privacy CI checks
├── sql/                # 01_data_validation.sql .. 04_reporting_views.sql
├── src/
│   ├── ingestion/      # Schema-enforced Bronze CSV/JSON loaders
│   ├── cleaning/       # Deduplication, UTC->IST timestamps, city map, refund linkage
│   ├── transformations/# Feature engineering, unit economics, store-nights, ITT
│   ├── database/       # DDL schema, migrations, Neon COPY migration & loader
│   ├── analytics/      # 12 mandatory questions, hourly/city/store/customer/ITT & validation
│   ├── ai/             # Gemini Helium / Groq / OpenAI allowlisted tools & guardrails
│   ├── insights/       # Automated discovery, recommendations & grounded brief helper
│   └── utils/          # Constants & Spark session helpers
├── streamlit_app/      # Modular st.navigation app + views/ + components/ + services/
├── ui/                 # Shared dark design system: tokens, fonts, icons, charts, shell
├── tests/              # Automated pytest unit, financial, AI, UI & parity test suite
├── .env.example        # Safe configuration template (no credentials committed)
├── .gitignore          # Excludes .env, secrets.toml, raw data, Parquet outputs, venv & logs
├── AUDIT.md            # Pre-redesign visual hierarchy audit & baseline snapshot record
├── CHANGELOG.md        # UI redesign changelog (Stages P0–P2 & Page 7 copilot polish)
├── LICENSE             # MIT License
├── PLAN.md             # Staged UI redesign implementation blueprint
├── pytest.ini
├── requirements.txt    # Lean Streamlit + Neon PostgreSQL Cloud runtime dependencies
├── requirements-etl.txt# Full PySpark ETL & pytest suite dependencies
└── run_pipeline.py     # Idempotent Bronze -> Silver -> Gold -> PostgreSQL entrypoint
```

---

## Local Setup & Execution Commands

### 1. Prerequisites
- Python `3.12+` (plus Eclipse Temurin JDK `17` when running PySpark ETL locally)
- Local PostgreSQL `16+`/`18` **or** a Neon PostgreSQL database (`DATABASE_URL` with `sslmode=require`)
- Source dataset files from `zippto_night_owl_v1.1.zip` placed under `data/raw/` *(raw customer/order datasets are excluded from GitHub — see [data/README.md](data/README.md))*

### 2. Environment Setup
```powershell
git clone https://github.com/Gajanan1904/zippto-night-owl.git
cd zippto-night-owl

python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Install Streamlit app dependencies (or requirements-etl.txt for PySpark + pytest)
pip install -r requirements-etl.txt

Copy-Item .env.example .env
# Edit .env locally and configure DATABASE_URL (for Neon) or PG_HOST/PG_USER/PG_PASSWORD (for local Postgres)
```

### 3. Run ETL, Migration & Automated Tests
```powershell
# Full idempotent PySpark Bronze -> Silver -> Gold -> PostgreSQL load + reporting views
.\.venv\Scripts\python.exe run_pipeline.py

# Or migrate verified local PostgreSQL schemas, 17 tables & 8 reporting views to Neon
.\.venv\Scripts\python.exe src\database\migrate_to_neon.py --source-env <PATH_TO_LOCAL_ENV>

# Validate PostgreSQL vs Gold Parquet metrics across all 12 questions
.\.venv\Scripts\python.exe src\analytics\validate_metrics.py

# Run automated test suite
.\.venv\Scripts\pytest.exe -v
```

### 4. Launch Streamlit Locally & Connect Power BI
```powershell
.\.venv\Scripts\streamlit.exe run streamlit_app/app.py
```
For **Power BI Desktop**, connect to PostgreSQL (`reporting.*` views deployed by [sql/04_reporting_views.sql](sql/04_reporting_views.sql)) using the DAX measures in [powerbi/README.md](powerbi/README.md).

---

## Deploying to Streamlit Community Cloud (with Neon PostgreSQL)

1. Push the repository (`main` branch) to GitHub (`Gajanan1904/zippto-night-owl`).
2. Sign in to **Streamlit Community Cloud** (`https://share.streamlit.io/`) and click **Create app** -> **Deploy a public app from GitHub**.
3. Configure deployment settings:
   - **Repository:** `Gajanan1904/zippto-night-owl`
   - **Branch:** `main`
   - **Main file path:** `streamlit_app/app.py`
4. Open **Advanced settings** -> **Secrets** and paste your Neon connection string in TOML format (never commit secrets to Git):
   ```toml
   DATABASE_URL = "postgresql://<NEON_USER>:<NEON_PASSWORD>@<NEON_ENDPOINT_HOST>/<DB_NAME>?sslmode=require"
   ENABLE_AI_ANALYST = "true"
   AI_PROVIDER = "gemini"
   GEMINI_MODEL = "gemini-helium"
   GEMINI_API_KEY = "<YOUR_GEMINI_API_KEY>"
   ENABLE_AI_NARRATIVE = "false"
   LOG_LEVEL = "INFO"
   ```
5. Click **Deploy!** (`requirements.txt` installs lean runtime packages automatically while `config/settings.py` reads both database and AI credentials safely from `st.secrets` or `.env`).

---

## NIGHT OWL AI Analyst & Responsible AI

NIGHT OWL includes a grounded conversational BI assistant ([07_ai_analyst.py](streamlit_app/views/07_ai_analyst.py)) under **Decision Engine → AI Analyst**, built strictly with Python stdlib HTTPS (`urllib.request`) so [requirements.txt](requirements.txt) requires zero extra dependencies.

- **Model Choice & Configuration:** Defaults to **Google Gemini Helium** (`AI_PROVIDER=gemini`, `GEMINI_MODEL=gemini-helium`, `ENABLE_AI_ANALYST=true`) via Google AI Studio / Gemini Developer API (`v1beta/models/gemini-helium:generateContent` with `x-goog-api-key` header and structured JSON synthesis), with optional Groq (`AI_PROVIDER=groq`, `GROQ_MODEL=openai/gpt-oss-120b`) and OpenAI (`AI_PROVIDER=openai`, `OPENAI_MODEL=gpt-4o-mini`) support configured strictly via env/`.env` or Streamlit Cloud Secrets.
- **9 Read-Only Allowlisted Analytical Tools ([tools.py](src/ai/tools.py)):** The LLM never writes or executes arbitrary SQL and never receives DB credentials. Every analytical query runs through validated wrappers over Neon PostgreSQL (`live_postgresql`) or the privacy-safe aggregate snapshot (`offline_aggregate_snapshot`), covering executive KPIs (`Q1–Q12`), cities, hourly operations, store-night break-even, aggregate customer cohorts, ITT experiment inference (Welch + 2,000-rep bootstrap + MDE + exploratory TOST), negative-margin/refund diagnostics, P0–P2 recommendations, and the deterministic Scenario Simulator.
- **Guardrails & Outage Honesty ([guardrails.py](src/ai/guardrails.py) & [provider.py](src/ai/provider.py)):**
  - **Pre-flight privacy & SQL blocks:** Automatically refuses PII (`customer_id`, email, order ID lists) and raw SQL/credential probes before calling any provider.
  - **Zero fabricated answers:** If `GEMINI_API_KEY` is missing, `ENABLE_AI_ANALYST=false`, or the API returns HTTP `429`/network errors, the page displays an explicit **`AI provider not configured`** / **`AI provider request failed`** alert alongside the working **Deterministic Tool Inspector** so verified figures remain inspectable without synthetic AI text.
  - **Epistemic & statistical discipline:** Separates `OBSERVED HISTORICAL`, `EXPERIMENT ITT`, `MODELLED ESTIMATE`, and `DATA GAP` badges; preserves non-equivalence warnings (`p = 0.275` on day orders does **not** prove zero cannibalization); and explicitly notes fixed-volume simulator assumptions and missing dataset fields (SKUs, weather, competitor pricing, store coordinates).

---

## Outage Resilience, Reproducible Notebooks & CI

- **Neon Primary + Privacy-Safe Outage Fallback:** Live Neon queries are cached for `300s` (`streamlit_app/services/data_service.py`) alongside a `20s` health probe. If Neon is temporarily unavailable or `NIGHT_OWL_FORCE_OFFLINE=true`, the dashboard automatically switches to pre-aggregated metrics in `streamlit_app/data/offline_demo_snapshot.json` (zero customer IDs, order IDs, emails, or credentials), displays an unmistakable **`Offline snapshot mode`** banner on every page, and recovers live mode automatically once connectivity returns.
- **Reproducible Notebooks (`notebooks/`):**
  - [01_data_exploration.ipynb](notebooks/01_data_exploration.ipynb): Schema overview, mandatory Q1–Q7 metrics, hourly night profitability, and city scorecard.
  - [02_data_quality.ipynb](notebooks/02_data_quality.ipynb): ETL audit log, UTC/IST boundary verification, deduplication breakdown, FK integrity, and live-vs-snapshot reconciliation.
  - [03_advanced_analysis.ipynb](notebooks/03_advanced_analysis.ipynb): Zero-safe store-night break-even, sub-₹296 basket economics, Welch + 2,000-rep bootstrap ITT stats, MDE, and exploratory post-hoc TOST cannibalization sensitivity.
- **Automated CI (`.github/workflows/ci.yml`):** On every push/PR, GitHub Actions installs Eclipse Temurin JDK 17 + `requirements-etl.txt`, enforces zero runtime `pyspark` imports across both `streamlit_app/` and `ui/` via `scripts/check_repo_hygiene.py`, validates icons, notebooks, and secret/PII exclusion, and executes `pytest` completely offline without database credentials.

---

## License

Released under the [MIT License](LICENSE).
