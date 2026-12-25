# Analytical Methodology — NIGHT OWL

## 1. Pipeline Reproducibility & Idempotency
- Every execution generates an `etl_run_id` (UUID + timestamp) and records stage metrics in `staging.etl_audit_log`.
- Silver & Gold Parquet files are written atomically (`overwrite` mode per curated layer partition/table while `data/raw/` remains untouched).
- PostgreSQL loads occur inside explicit SQLAlchemy transactions (`TRUNCATE ... RESTART IDENTITY CASCADE` or staged table swap / upsert within transaction blocks) so running `python run_pipeline.py` twice produces identical row counts and identical SQL results with zero duplicates.

## 2. Spark-to-PostgreSQL Verification
- After ETL completion, a cross-engine reconciliation script (`src/analytics/mandatory_questions.py` / `tests/test_reproducibility.py`) compares key metrics between:
  1. PySpark Gold Parquet tables
  2. PostgreSQL `analytics.*` & `reporting.*` views
  3. Direct raw-file validation baselines

## 3. Responsible AI Usage & Verification Protocol
- Any optional LLM summary layer only formats pre-computed verified PostgreSQL numbers passed in structured JSON context.
- Every analytical hypothesis, SQL query, and chart value is programmatically executed and reconciled against PostgreSQL before presentation.
- See `reports/business_findings.md` for documented AI hypothesis verification, including an explicit example of an AI-induced methodological pitfall (naive timestamp/refund attribution or order-level denominator bias) detected and corrected by deterministic validation.
