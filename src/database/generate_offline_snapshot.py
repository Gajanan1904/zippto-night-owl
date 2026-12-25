"""Generate compact, privacy-safe aggregate offline demo snapshot from Neon reporting views."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config.settings import get_settings  # noqa: E402
from src.analytics.city_analysis import get_city_daily_trends, get_city_scorecard  # noqa: E402
from src.analytics.customer_analysis import (  # noqa: E402
    get_customer_segment_summary,
    get_night_frequency_distribution,
)
from src.analytics.experiment_analysis import run_experiment_statistical_analysis  # noqa: E402
from src.analytics.hourly_analysis import get_hourly_city_matrix, get_hourly_operations  # noqa: E402
from src.analytics.mandatory_questions import compute_mandatory_questions_from_db  # noqa: E402
from src.analytics.store_analysis import (  # noqa: E402
    get_store_night_hour_zeros,
    get_store_performance,
)
from src.database.connection import get_engine  # noqa: E402
from src.database.repositories import query_dataframe  # noqa: E402
from src.insights.discovery import (  # noqa: E402
    get_basket_negative_margin_diagnostics,
    get_city_experiment_breakdown,
    get_delay_vs_refund_check,
    get_weekly_night_trajectory,
)
from src.insights.recommendations import generate_evidence_based_recommendations  # noqa: E402


def _df_records(df: pd.DataFrame) -> list[dict[str, Any]]:
    """Serialize DataFrame cleanly to JSON-native records (converting dates/Decimals)."""
    clean = df.copy()
    for col in clean.columns:
        if pd.api.types.is_datetime64_any_dtype(clean[col]):
            clean[col] = clean[col].dt.strftime("%Y-%m-%d %H:%M:%S")
        elif clean[col].dtype == object:
            clean[col] = clean[col].apply(
                lambda v: v.isoformat() if hasattr(v, "isoformat") else v
            )
    return json.loads(clean.to_json(orient="records", date_format="iso"))


def generate_snapshot(output_path: Path) -> dict[str, Any]:
    settings = get_settings()
    engine = get_engine(settings.db)
    try:
        exec_kpis = query_dataframe(
            engine, "SELECT * FROM reporting.v_executive_kpis ORDER BY day_part DESC;"
        )
        waterfall = query_dataframe(
            engine, "SELECT * FROM reporting.v_unit_economics_waterfall;"
        )
        stores_meta = query_dataframe(
            engine,
            "SELECT store_id, city, night_enabled FROM analytics.stores ORDER BY city, store_id;",
        )
        audit_log = query_dataframe(
            engine,
            """
            SELECT stage_name, source_table, original_row_count, processed_row_count,
                   removed_row_count, removal_reason, validation_result,
                   TO_CHAR(recorded_at_ist, 'YYYY-MM-DD HH24:MI:SS') AS recorded_at_ist
            FROM staging.etl_audit_log
            ORDER BY audit_id;
            """,
        )

        mq_list = compute_mandatory_questions_from_db(engine)
        mq_records = [
            {
                "question_id": mq.question_id,
                "title": mq.title,
                "result_summary": mq.result_summary,
                "validation_note": mq.validation_note,
                "rows": _df_records(mq.data),
            }
            for mq in mq_list
        ]

        hourly_store_agg = query_dataframe(
            engine,
            """
            SELECT
                store_id,
                city_clean AS city,
                hour_ist,
                day_part,
                is_night,
                COUNT(*) AS delivered_orders,
                ROUND(SUM(gmv), 2) AS gross_gmv,
                ROUND(SUM(refund_amount), 2) AS refund_amount,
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
            WHERE since_launch = TRUE
            GROUP BY store_id, city_clean, hour_ist, day_part, is_night
            ORDER BY store_id, hour_ist;
            """,
        )
        hourly_all = get_hourly_operations(engine, night_only=False)
        hourly_matrix_night = get_hourly_city_matrix(engine, night_only=True)
        hourly_matrix_all = get_hourly_city_matrix(engine, night_only=False)
        city_scorecard = get_city_scorecard(engine)
        city_daily_trends = query_dataframe(
            engine,
            "SELECT * FROM reporting.v_daily_night_vs_day_trends ORDER BY order_date_ist, city, day_part;",
        )
        store_perf = get_store_performance(engine, city=None)
        store_zeros = get_store_night_hour_zeros(engine)

        cities = sorted(stores_meta["city"].unique().tolist())
        segments_by_city = {"All Cities": _df_records(get_customer_segment_summary(engine))}
        freq_by_city = {"All Cities": _df_records(get_night_frequency_distribution(engine))}
        for c in cities:
            segments_by_city[c] = _df_records(get_customer_segment_summary(engine, city=c))
            freq_by_city[c] = _df_records(get_night_frequency_distribution(engine, city=c))

        exp = run_experiment_statistical_analysis(engine)
        recs = generate_evidence_based_recommendations(engine)

        snapshot: dict[str, Any] = {
            "metadata": {
                "schema_version": "1.0",
                "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "source_notice": (
                    "Pre-computed privacy-safe aggregate demo snapshot derived from verified reporting views. "
                    "Contains zero customer IDs, personal data, raw orders, or credentials."
                ),
            },
            "executive_kpis": _df_records(exec_kpis),
            "waterfall": _df_records(waterfall),
            "mandatory_questions": mq_records,
            "stores": _df_records(stores_meta),
            "hourly_operations_all": _df_records(hourly_all),
            "hourly_store_aggregates": _df_records(hourly_store_agg),
            "hourly_matrix_night": _df_records(hourly_matrix_night),
            "hourly_matrix_all": _df_records(hourly_matrix_all),
            "city_scorecard": _df_records(city_scorecard),
            "city_daily_trends": _df_records(city_daily_trends),
            "store_performance": _df_records(store_perf),
            "store_night_hour_zeros": _df_records(store_zeros),
            "customer_segments_by_city": segments_by_city,
            "night_frequency_by_city": freq_by_city,
            "experiment_analysis": {
                "itt_summary": _df_records(exp["itt_summary"]),
                "order_unit_economics": _df_records(exp["order_unit_economics"]),
                "tests": exp["tests"],
            },
            "basket_diagnostics": _df_records(get_basket_negative_margin_diagnostics(engine)),
            "delay_vs_refund": _df_records(get_delay_vs_refund_check(engine)),
            "weekly_trajectory": _df_records(get_weekly_night_trajectory(engine)),
            "city_experiment_breakdown": _df_records(get_city_experiment_breakdown(engine)),
            "audit_log": _df_records(audit_log),
            "recommendations": [
                {
                    "priority": r.priority,
                    "title": r.title,
                    "target_scope": r.target_scope,
                    "problem_evidence": r.problem_evidence,
                    "recommended_action": r.recommended_action,
                    "expected_impact_basis": r.expected_impact_basis,
                    "risk_or_caveat": r.risk_or_caveat,
                }
                for r in recs
            ],
        }
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(
            json.dumps(snapshot, separators=(",", ":"), ensure_ascii=False), encoding="utf-8"
        )
        print(f"Wrote offline aggregate snapshot to {output_path} ({output_path.stat().st_size:,} bytes)")
        return snapshot
    finally:
        engine.dispose()


if __name__ == "__main__":
    out = PROJECT_ROOT / "streamlit_app" / "data" / "offline_demo_snapshot.json"
    generate_snapshot(out)
