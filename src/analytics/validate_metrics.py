"""Cross-engine validation comparing PySpark Gold Parquet vs PostgreSQL reporting tables."""

from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import pandas as pd  # noqa: E402

from config.settings import get_settings  # noqa: E402
from src.analytics.mandatory_questions import compute_mandatory_questions_from_db  # noqa: E402
from src.database.connection import get_engine  # noqa: E402
from src.database.repositories import query_dataframe  # noqa: E402


def run_validation() -> int:
    settings = get_settings()
    engine = get_engine(settings.db)
    try:
        mq_list = compute_mandatory_questions_from_db(
            engine,
            gold_dir=settings.gold_data_dir,
            processed_dir=settings.processed_data_dir,
        )
        print("=== 12 MANDATORY QUESTIONS (POSTGRESQL + SPARK RECONCILIATION) ===")
        for mq in mq_list:
            status = "PASS" if mq.spark_reconciled else "FAIL"
            print(f"[{status}] {mq.question_id} | {mq.title}: {mq.result_summary}")

        # Detailed numeric reconciliation between PostgreSQL and Gold Parquet
        pg_exec = query_dataframe(
            engine,
            "SELECT * FROM reporting.v_executive_kpis ORDER BY day_part DESC;",
        )
        pq_op = pd.read_parquet(settings.gold_data_dir / "order_profitability")
        pq_sn = pd.read_parquet(settings.gold_data_dir / "store_night_economics")

        since_pq = pq_op[pq_op["since_launch"]]
        pq_night = since_pq[since_pq["is_night"]]
        pq_day = since_pq[~since_pq["is_night"]]

        pg_night_row = pg_exec[pg_exec["day_part"] == "Night"].iloc[0]
        pg_day_row = pg_exec[pg_exec["day_part"] == "Day"].iloc[0]

        checks = {
            "night_orders_diff": abs(int(pg_night_row["delivered_orders"]) - len(pq_night)),
            "day_orders_diff": abs(int(pg_day_row["delivered_orders"]) - len(pq_day)),
            "night_total_contrib_diff": abs(
                float(pg_night_row["total_contribution"])
                - (float(pq_night["variable_contribution"].sum()) - float(pq_sn["night_store_fixed_cost"].sum()))
            ),
            "day_total_contrib_diff": abs(
                float(pg_day_row["total_contribution"]) - float(pq_day["variable_contribution"].sum())
            ),
        }
        print("\n=== CROSS-ENGINE DELTAS (PG vs SPARK PARQUET) ===")
        print(json.dumps(checks, indent=2))
        if any(v > 1.0 for v in checks.values()):
            print("CROSS-ENGINE VALIDATION FAILED!", file=sys.stderr)
            return 1
        print("ALL CROSS-ENGINE CHECKS PASSED!")
        return 0
    finally:
        engine.dispose()


if __name__ == "__main__":
    sys.exit(run_validation())
