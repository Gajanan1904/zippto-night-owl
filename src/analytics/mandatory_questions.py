"""Authoritative execution and cross-engine reconciliation for the 12 mandatory questions."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable

import pandas as pd
from sqlalchemy.engine import Engine

from src.database.repositories import query_dataframe


@dataclass(frozen=True)
class MandatoryQuestionResult:
    """Structured answer entry for one mandatory business question."""

    question_id: str
    title: str
    result_summary: str
    data: pd.DataFrame
    spark_reconciled: bool
    validation_note: str


def compute_mandatory_questions_from_db(
    engine: Engine,
    gold_dir: Path | None = None,
    processed_dir: Path | None = None,
    question_ids: Iterable[str] | None = None,
) -> list[MandatoryQuestionResult]:
    """Run requested mandatory queries concurrently against PostgreSQL and validate against Parquet."""
    requested = {str(q).strip().upper() for q in question_ids} if question_ids else None

    # Load Gold/Silver Parquet baselines once when available for full cross-engine verification
    pq_op = (
        pd.read_parquet(gold_dir / "order_profitability")
        if gold_dir and (gold_dir / "order_profitability").exists()
        else None
    )
    pq_sn = (
        pd.read_parquet(gold_dir / "store_night_economics")
        if gold_dir and (gold_dir / "store_night_economics").exists()
        else None
    )
    pq_cp = (
        pd.read_parquet(gold_dir / "city_profitability")
        if gold_dir and (gold_dir / "city_profitability").exists()
        else None
    )
    pq_cm = (
        pd.read_parquet(gold_dir / "customer_metrics")
        if gold_dir and (gold_dir / "customer_metrics").exists()
        else None
    )
    pq_exp = (
        pd.read_parquet(gold_dir / "experiment_results")
        if gold_dir and (gold_dir / "experiment_results").exists()
        else None
    )
    pq_audit = (
        pd.read_parquet(processed_dir / "etl_audit_log")
        if processed_dir and (processed_dir / "etl_audit_log").exists()
        else None
    )

    def _run_q1() -> MandatoryQuestionResult:
        q1_df = query_dataframe(
            engine,
            """
            SELECT COUNT(*) AS total_delivered_orders
            FROM analytics.clean_orders
            WHERE status = 'DELIVERED';
            """,
        )
        q1_val = int(q1_df.iloc[0]["total_delivered_orders"])
        q1_match = (len(pq_op) == q1_val) if pq_op is not None else False
        return MandatoryQuestionResult(
            question_id="Q1",
            title="Total Delivered Orders (All 16 Weeks)",
            result_summary=f"{q1_val:,} delivered orders",
            data=q1_df,
            spark_reconciled=q1_match,
            validation_note="Reconciled against Gold order_profitability Parquet row count",
        )

    def _run_q2() -> MandatoryQuestionResult:
        q2_df = query_dataframe(
            engine,
            """
            WITH city_orders AS (
                SELECT city_clean AS city, COUNT(*) AS delivered_orders, ROUND(SUM(gmv), 2) AS gross_gmv
                FROM analytics.clean_orders
                WHERE status = 'DELIVERED' AND since_launch = TRUE
                GROUP BY city_clean
            ),
            city_refunds AS (
                SELECT original_city AS city, ROUND(SUM(refund_amount), 2) AS refunded_gmv
                FROM analytics.refunds
                WHERE original_since_launch = TRUE
                GROUP BY original_city
            )
            SELECT
                RANK() OVER (ORDER BY (o.gross_gmv - COALESCE(r.refunded_gmv, 0)) DESC) AS city_rank,
                o.city,
                o.delivered_orders,
                o.gross_gmv,
                COALESCE(r.refunded_gmv, 0.00) AS refunded_gmv,
                ROUND(o.gross_gmv - COALESCE(r.refunded_gmv, 0.00), 2) AS net_gmv
            FROM city_orders o
            LEFT JOIN city_refunds r ON o.city = r.city
            ORDER BY city_rank;
            """,
        )
        q2_match = (
            abs(float(pq_cp["net_gmv"].sum()) - float(q2_df["net_gmv"].sum())) < 1.0
            if pq_cp is not None
            else False
        )
        top_city = q2_df.iloc[0]
        return MandatoryQuestionResult(
            question_id="Q2",
            title="Net GMV by City Since Launch",
            result_summary=f"#1 {top_city['city']}: ₹{top_city['net_gmv']:,.2f}",
            data=q2_df,
            spark_reconciled=q2_match,
            validation_note="Refunds attributed to original order timestamp & standardized city",
        )

    def _run_q3() -> MandatoryQuestionResult:
        q3_df = query_dataframe(
            engine,
            """
            SELECT
                COUNT(*) FILTER (WHERE is_night = TRUE) AS night_orders,
                COUNT(*) FILTER (WHERE is_night = FALSE) AS day_orders,
                COUNT(*) AS total_orders_since_launch,
                ROUND(COUNT(*) FILTER (WHERE is_night = TRUE) * 100.0 / COUNT(*), 4) AS night_order_share_pct
            FROM analytics.clean_orders
            WHERE status = 'DELIVERED' AND since_launch = TRUE;
            """,
        )
        r3 = q3_df.iloc[0]
        q3_match = (
            int(pq_op[pq_op["since_launch"] & pq_op["is_night"]].shape[0]) == int(r3["night_orders"])
            if pq_op is not None
            else False
        )
        return MandatoryQuestionResult(
            question_id="Q3",
            title="Night Order Share Since Launch",
            result_summary=f"{float(r3['night_order_share_pct']):.2f}% ({int(r3['night_orders']):,} / {int(r3['total_orders_since_launch']):,})",
            data=q3_df,
            spark_reconciled=q3_match,
            validation_note="Night defined strictly as [00:00, 04:00) IST on or after 2026-09-28",
        )

    def _run_q4() -> MandatoryQuestionResult:
        q4_df = query_dataframe(
            engine,
            """
            SELECT
                day_part,
                COUNT(*) AS delivered_orders,
                ROUND(SUM(gmv), 2) AS total_gmv,
                ROUND(AVG(gmv), 2) AS avg_order_value_gmv
            FROM analytics.clean_orders
            WHERE status = 'DELIVERED' AND since_launch = TRUE
            GROUP BY day_part
            ORDER BY day_part DESC;
            """,
        )
        n_aov = float(q4_df.loc[q4_df["day_part"] == "Night", "avg_order_value_gmv"].iloc[0])
        d_aov = float(q4_df.loc[q4_df["day_part"] == "Day", "avg_order_value_gmv"].iloc[0])
        q4_match = (
            abs(float(pq_op[pq_op["since_launch"] & pq_op["is_night"]]["gmv"].mean()) - n_aov) < 0.02
            if pq_op is not None
            else False
        )
        return MandatoryQuestionResult(
            question_id="Q4",
            title="Average Order Value (GMV) Night vs Day",
            result_summary=f"Night ₹{n_aov:,.2f} vs Day ₹{d_aov:,.2f}",
            data=q4_df,
            spark_reconciled=q4_match,
            validation_note="Gross GMV across delivered since-launch orders",
        )

    def _run_q5() -> MandatoryQuestionResult:
        q5_df = query_dataframe(
            engine,
            """
            SELECT
                day_part,
                COUNT(*) AS delivered_orders,
                COUNT(*) FILTER (WHERE is_on_time = TRUE) AS on_time_orders,
                ROUND(COUNT(*) FILTER (WHERE is_on_time = TRUE) * 100.0 / COUNT(*), 2) AS on_time_pct
            FROM analytics.clean_orders
            WHERE status = 'DELIVERED' AND since_launch = TRUE
            GROUP BY day_part
            ORDER BY day_part DESC;
            """,
        )
        n_ot = float(q5_df.loc[q5_df["day_part"] == "Night", "on_time_pct"].iloc[0])
        d_ot = float(q5_df.loc[q5_df["day_part"] == "Day", "on_time_pct"].iloc[0])
        q5_match = (
            abs(float(pq_op[pq_op["since_launch"] & pq_op["is_night"]]["is_on_time"].mean() * 100.0) - n_ot) < 0.02
            if pq_op is not None
            else False
        )
        return MandatoryQuestionResult(
            question_id="Q5",
            title="On-Time Delivery % Night vs Day",
            result_summary=f"Night {n_ot:.2f}% (15m SLA) vs Day {d_ot:.2f}% (10m SLA)",
            data=q5_df,
            spark_reconciled=q5_match,
            validation_note="Delivered within promised_minutes",
        )

    def _run_q6() -> MandatoryQuestionResult:
        q6_df = query_dataframe(
            engine,
            """
            SELECT
                day_part,
                delivered_orders,
                net_revenue,
                rider_cost,
                packaging_cost,
                variable_contribution,
                store_nights,
                night_store_fixed_cost,
                total_contribution,
                contribution_per_order
            FROM reporting.v_executive_kpis
            ORDER BY day_part DESC;
            """,
        )
        n_cm = float(q6_df.loc[q6_df["day_part"] == "Night", "contribution_per_order"].iloc[0])
        d_cm = float(q6_df.loc[q6_df["day_part"] == "Day", "contribution_per_order"].iloc[0])
        n_tot = float(q6_df.loc[q6_df["day_part"] == "Night", "total_contribution"].iloc[0])
        q6_match = (
            abs(
                (
                    float(pq_op[pq_op["since_launch"] & pq_op["is_night"]]["variable_contribution"].sum())
                    - float(pq_sn["night_store_fixed_cost"].sum())
                )
                - n_tot
            )
            < 1.0
            if (pq_op is not None and pq_sn is not None)
            else False
        )
        return MandatoryQuestionResult(
            question_id="Q6",
            title="Contribution Margin per Order (Night vs Day)",
            result_summary=(
                f"Night {'-' if n_cm < 0 else ''}₹{abs(n_cm):,.2f}/order "
                f"vs Day {'+' if d_cm > 0 else ('-' if d_cm < 0 else '')}₹{abs(d_cm):,.2f}/order"
            ),
            data=q6_df,
            spark_reconciled=q6_match,
            validation_note="Includes 896 night store-nights (₹2,060,800) exclusively in Night totals",
        )

    def _run_q7() -> MandatoryQuestionResult:
        q7_df = query_dataframe(
            engine,
            """
            SELECT
                RANK() OVER (ORDER BY contribution_per_order ASC) AS worst_rank,
                city,
                delivered_orders,
                store_nights,
                net_revenue,
                rider_cost,
                packaging_cost,
                night_store_fixed_cost,
                total_contribution,
                contribution_per_order
            FROM reporting.v_city_performance
            WHERE is_night = TRUE
            ORDER BY contribution_per_order ASC;
            """,
        )
        worst = q7_df.iloc[0]
        q7_match = (
            str(pq_cp[pq_cp["is_night"]].sort_values("contribution_per_order").iloc[0]["city"])
            == str(worst["city"])
            if pq_cp is not None
            else False
        )
        worst_cm = float(worst["contribution_per_order"])
        return MandatoryQuestionResult(
            question_id="Q7",
            title="Worst City for Night Contribution Margin per Order",
            result_summary=f"{worst['city']}: {'-' if worst_cm < 0 else ''}₹{abs(worst_cm):,.2f}/order",
            data=q7_df,
            spark_reconciled=q7_match,
            validation_note="All 4 cities ranked by night contribution per delivered order",
        )

    def _run_q8() -> MandatoryQuestionResult:
        q8_df = query_dataframe(
            engine,
            """
            WITH night_cust AS (
                SELECT customer_id, COUNT(*) AS night_orders
                FROM analytics.clean_orders
                WHERE status = 'DELIVERED' AND since_launch = TRUE AND is_night = TRUE
                GROUP BY customer_id
            )
            SELECT
                COUNT(*) AS night_active_customers,
                COUNT(*) FILTER (WHERE night_orders >= 2) AS night_repeat_customers,
                ROUND(COUNT(*) FILTER (WHERE night_orders >= 2) * 100.0 / COUNT(*), 2) AS night_repeat_rate_pct
            FROM night_cust;
            """,
        )
        r8 = q8_df.iloc[0]
        q8_match = (
            int(pq_cm[pq_cm["is_night_repeat"]].shape[0]) == int(r8["night_repeat_customers"])
            if pq_cm is not None
            else False
        )
        return MandatoryQuestionResult(
            question_id="Q8",
            title="Night Customer Repeat Rate (>=2 Night Orders)",
            result_summary=f"{float(r8['night_repeat_rate_pct']):.2f}% ({int(r8['night_repeat_customers']):,} / {int(r8['night_active_customers']):,})",
            data=q8_df,
            spark_reconciled=q8_match,
            validation_note="Among customers with >=1 delivered night order since launch",
        )

    def _run_q9() -> MandatoryQuestionResult:
        q9_df = query_dataframe(
            engine,
            """
            SELECT
                day_part,
                gross_gmv,
                refunded_gmv,
                refund_rate_pct
            FROM reporting.v_executive_kpis
            ORDER BY day_part DESC;
            """,
        )
        n_rr = float(q9_df.loc[q9_df["day_part"] == "Night", "refund_rate_pct"].iloc[0])
        d_rr = float(q9_df.loc[q9_df["day_part"] == "Day", "refund_rate_pct"].iloc[0])
        q9_match = (
            abs(
                (
                    float(pq_op[pq_op["since_launch"] & pq_op["is_night"]]["refund_amount"].sum())
                    * 100.0
                    / float(pq_op[pq_op["since_launch"] & pq_op["is_night"]]["gmv"].sum())
                )
                - n_rr
            )
            < 0.02
            if pq_op is not None
            else False
        )
        return MandatoryQuestionResult(
            question_id="Q9",
            title="Refund Rate (Refunded GMV % of Gross GMV)",
            result_summary=f"Night {n_rr:.2f}% vs Day {d_rr:.2f}%",
            data=q9_df,
            spark_reconciled=q9_match,
            validation_note="Refunds linked to original order_id & attributed to original timestamp",
        )

    def _run_q10() -> MandatoryQuestionResult:
        q10_df = query_dataframe(
            engine,
            """
            SELECT
                stage_name,
                original_row_count,
                processed_row_count,
                removed_row_count,
                removal_reason,
                validation_result
            FROM staging.etl_audit_log
            WHERE stage_name = 'deduplication_orders'
            ORDER BY audit_id DESC
            LIMIT 1;
            """,
        )
        r10 = q10_df.iloc[0]
        q10_match = (
            int(pq_audit[pq_audit["stage_name"] == "deduplication_orders"].iloc[-1]["removed_row_count"])
            == int(r10["removed_row_count"])
            if pq_audit is not None
            else False
        )
        return MandatoryQuestionResult(
            question_id="Q10",
            title="Duplicate Order Rows Removed",
            result_summary=f"{int(r10['removed_row_count']):,} duplicate rows removed",
            data=q10_df,
            spark_reconciled=q10_match,
            validation_note=str(r10["removal_reason"]),
        )

    def _run_q11() -> MandatoryQuestionResult:
        q11_df = query_dataframe(
            engine,
            """
            SELECT
                COUNT(*) AS total_raw_rows,
                COUNT(*) FILTER (WHERE is_utc_source = TRUE) AS raw_utc_rows,
                COUNT(*) FILTER (WHERE source_system = 'legacy_pos') AS legacy_pos_rows,
                ROUND(COUNT(*) FILTER (WHERE is_utc_source = TRUE) * 100.0 / COUNT(*), 2) AS utc_share_pct
            FROM raw.raw_orders;
            """,
        )
        r11 = q11_df.iloc[0]
        q11_match = (
            int(pq_audit[pq_audit["stage_name"] == "bronze_ingestion_orders"].iloc[-1]["original_row_count"])
            == int(r11["total_raw_rows"])
            if pq_audit is not None
            else False
        )
        return MandatoryQuestionResult(
            question_id="Q11",
            title="Raw Order Rows Stamped in UTC",
            result_summary=f"{int(r11['raw_utc_rows']):,} rows ({float(r11['utc_share_pct']):.2f}%)",
            data=q11_df,
            spark_reconciled=q11_match,
            validation_note="Identified from source_system='legacy_pos' and ISO 'Z' suffix",
        )

    def _run_q12() -> MandatoryQuestionResult:
        q12_df = query_dataframe(
            engine,
            """
            SELECT
                experiment_group,
                assigned_users,
                night_active_users,
                night_orders,
                night_orders_per_assigned_user,
                night_conversion_rate_pct,
                lift_orders_per_user_pct
            FROM reporting.v_experiment_itt
            ORDER BY experiment_group DESC;
            """,
        )
        free_row = q12_df.loc[q12_df["experiment_group"] == "free_delivery"].iloc[0]
        ctrl_row = q12_df.loc[q12_df["experiment_group"] == "control"].iloc[0]
        q12_match = (
            int(pq_exp["night_orders"].sum()) == int(q12_df["night_orders"].sum())
            if pq_exp is not None
            else False
        )
        return MandatoryQuestionResult(
            question_id="Q12",
            title="Free-Delivery Experiment ITT Performance",
            result_summary=(
                f"Free {float(free_row['night_orders_per_assigned_user']):.4f} vs "
                f"Control {float(ctrl_row['night_orders_per_assigned_user']):.4f} "
                f"(+{float(free_row['lift_orders_per_user_pct']):.2f}% lift)"
            ),
            data=q12_df,
            spark_reconciled=q12_match,
            validation_note="Intention-to-Treat denominator includes all 42,000 assigned users",
        )

    runners: list[tuple[str, Callable[[], MandatoryQuestionResult]]] = [
        ("Q1", _run_q1),
        ("Q2", _run_q2),
        ("Q3", _run_q3),
        ("Q4", _run_q4),
        ("Q5", _run_q5),
        ("Q6", _run_q6),
        ("Q7", _run_q7),
        ("Q8", _run_q8),
        ("Q9", _run_q9),
        ("Q10", _run_q10),
        ("Q11", _run_q11),
        ("Q12", _run_q12),
    ]
    selected = [(qid, fn) for qid, fn in runners if requested is None or qid in requested]
    if len(selected) <= 1:
        return [fn() for _qid, fn in selected]

    with ThreadPoolExecutor(max_workers=min(4, len(selected))) as pool:
        futures = [pool.submit(fn) for _qid, fn in selected]
        return [fut.result() for fut in futures]
