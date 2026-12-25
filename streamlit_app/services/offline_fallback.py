"""Privacy-safe aggregate offline demo data loader for Neon outage fallback."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

import pandas as pd

from src.analytics.mandatory_questions import MandatoryQuestionResult
from src.insights.recommendations import BusinessRecommendation

DEFAULT_SNAPSHOT_PATH = (
    Path(__file__).resolve().parent.parent / "data" / "offline_demo_snapshot.json"
)


@lru_cache(maxsize=2)
def load_offline_snapshot(snapshot_path: str | None = None) -> dict[str, Any]:
    """Load and validate the aggregate demo snapshot JSON (zero PII/raw orders)."""
    path = Path(snapshot_path) if snapshot_path else DEFAULT_SNAPSHOT_PATH
    if not path.exists():
        raise FileNotFoundError(f"Offline fallback snapshot not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def offline_executive_kpis(snapshot_path: str | None = None) -> pd.DataFrame:
    snap = load_offline_snapshot(snapshot_path)
    return pd.DataFrame(snap["executive_kpis"])


def offline_waterfall_data(snapshot_path: str | None = None) -> pd.DataFrame:
    snap = load_offline_snapshot(snapshot_path)
    return pd.DataFrame(snap["waterfall"])


def offline_mandatory_questions(snapshot_path: str | None = None) -> list[MandatoryQuestionResult]:
    snap = load_offline_snapshot(snapshot_path)
    return [
        MandatoryQuestionResult(
            question_id=item["question_id"],
            title=item["title"],
            result_summary=item["result_summary"],
            data=pd.DataFrame(item["rows"]),
            spark_reconciled=False,
            validation_note=f"[OFFLINE AGGREGATE FALLBACK] {item['validation_note']}",
        )
        for item in snap["mandatory_questions"]
    ]


def offline_stores_metadata(snapshot_path: str | None = None) -> pd.DataFrame:
    snap = load_offline_snapshot(snapshot_path)
    return pd.DataFrame(snap["stores"])


def offline_hourly_operations(
    cities: tuple[str, ...] | None = None,
    store_ids: tuple[str, ...] | None = None,
    night_only: bool = True,
    snapshot_path: str | None = None,
) -> pd.DataFrame:
    snap = load_offline_snapshot(snapshot_path)
    df = pd.DataFrame(snap["hourly_store_aggregates"])
    if night_only:
        df = df[df["is_night"] == True]  # noqa: E712
    if cities:
        df = df[df["city"].isin(cities)]
    if store_ids:
        df = df[df["store_id"].isin(store_ids)]
    if df.empty:
        return pd.DataFrame()

    grp = (
        df.groupby(["hour_ist", "day_part", "is_night"], as_index=False)
        .agg(
            delivered_orders=("delivered_orders", "sum"),
            gross_gmv=("gross_gmv", "sum"),
            refund_amount=("refund_amount", "sum"),
            discounts=("discounts", "sum"),
            delivery_fees=("delivery_fees", "sum"),
            net_revenue=("net_revenue", "sum"),
            rider_cost=("rider_cost", "sum"),
            packaging_cost=("packaging_cost", "sum"),
            variable_contribution=("variable_contribution", "sum"),
            allocated_night_store_cost=("allocated_night_store_cost", "sum"),
            total_contribution=("total_contribution", "sum"),
            on_time_orders=("on_time_orders", "sum"),
        )
        .sort_values("hour_ist")
        .reset_index(drop=True)
    )
    grp["var_contrib_per_order"] = (grp["variable_contribution"] / grp["delivered_orders"]).round(2)
    grp["total_contrib_per_order"] = (grp["total_contribution"] / grp["delivered_orders"]).round(2)
    grp["on_time_pct"] = (grp["on_time_orders"] * 100.0 / grp["delivered_orders"]).round(2)
    grp["aov"] = (grp["gross_gmv"] / grp["delivered_orders"]).round(2)
    return grp.drop(columns=["on_time_orders"])


def offline_hourly_city_matrix(
    night_only: bool = True,
    snapshot_path: str | None = None,
) -> pd.DataFrame:
    snap = load_offline_snapshot(snapshot_path)
    key = "hourly_matrix_night" if night_only else "hourly_matrix_all"
    return pd.DataFrame(snap[key])


def offline_city_scorecard(snapshot_path: str | None = None) -> pd.DataFrame:
    snap = load_offline_snapshot(snapshot_path)
    return pd.DataFrame(snap["city_scorecard"])


def offline_city_daily_trends(
    city: str | None = None,
    snapshot_path: str | None = None,
) -> pd.DataFrame:
    snap = load_offline_snapshot(snapshot_path)
    df = pd.DataFrame(snap["city_daily_trends"])
    if "city" in df.columns:
        if city:
            sub = df[df["city"] == city].sort_values(["order_date_ist", "day_part"])
            return sub.reset_index(drop=True)
        grp = (
            df.groupby(["order_date_ist", "week_number", "day_part", "is_night", "since_launch"], as_index=False)
            .agg(
                delivered_orders=("delivered_orders", "sum"),
                gross_gmv=("gross_gmv", "sum"),
                net_gmv=("net_gmv", "sum"),
                net_revenue=("net_revenue", "sum"),
                variable_contribution=("variable_contribution", "sum"),
                total_contribution=("total_contribution", "sum"),
                on_time_orders=("on_time_orders", "sum"),
            )
            .sort_values(["order_date_ist", "day_part"])
            .reset_index(drop=True)
        )
        grp["on_time_pct"] = (grp["on_time_orders"] * 100.0 / grp["delivered_orders"]).round(2)
        return grp.drop(columns=["on_time_orders"])
    return df


def offline_store_performance(
    city: str | None = None,
    snapshot_path: str | None = None,
) -> pd.DataFrame:
    snap = load_offline_snapshot(snapshot_path)
    df = pd.DataFrame(snap["store_performance"])
    if city:
        df = df[df["city"] == city]
    return df.reset_index(drop=True)


def offline_store_night_hour_zeros(snapshot_path: str | None = None) -> pd.DataFrame:
    snap = load_offline_snapshot(snapshot_path)
    return pd.DataFrame(snap["store_night_hour_zeros"])


def offline_customer_segments(
    city: str | None = None,
    snapshot_path: str | None = None,
) -> pd.DataFrame:
    snap = load_offline_snapshot(snapshot_path)
    key = city if city and city in snap["customer_segments_by_city"] else "All Cities"
    return pd.DataFrame(snap["customer_segments_by_city"][key])


def offline_night_frequency_dist(
    city: str | None = None,
    snapshot_path: str | None = None,
) -> pd.DataFrame:
    snap = load_offline_snapshot(snapshot_path)
    key = city if city and city in snap["night_frequency_by_city"] else "All Cities"
    return pd.DataFrame(snap["night_frequency_by_city"][key])


def offline_experiment_analysis(snapshot_path: str | None = None) -> dict[str, Any]:
    snap = load_offline_snapshot(snapshot_path)
    exp = snap["experiment_analysis"]
    return {
        "itt_summary": pd.DataFrame(exp["itt_summary"]),
        "order_unit_economics": pd.DataFrame(exp["order_unit_economics"]),
        "tests": exp["tests"],
    }


def offline_basket_diagnostics(snapshot_path: str | None = None) -> pd.DataFrame:
    snap = load_offline_snapshot(snapshot_path)
    return pd.DataFrame(snap["basket_diagnostics"])


def offline_delay_vs_refund(snapshot_path: str | None = None) -> pd.DataFrame:
    snap = load_offline_snapshot(snapshot_path)
    return pd.DataFrame(snap["delay_vs_refund"])


def offline_weekly_trajectory(snapshot_path: str | None = None) -> pd.DataFrame:
    snap = load_offline_snapshot(snapshot_path)
    return pd.DataFrame(snap["weekly_trajectory"])


def offline_city_experiment_breakdown(snapshot_path: str | None = None) -> pd.DataFrame:
    snap = load_offline_snapshot(snapshot_path)
    return pd.DataFrame(snap["city_experiment_breakdown"])


def offline_recommendations(snapshot_path: str | None = None) -> list[BusinessRecommendation]:
    snap = load_offline_snapshot(snapshot_path)
    return [BusinessRecommendation(**item) for item in snap["recommendations"]]


def offline_audit_log(snapshot_path: str | None = None) -> pd.DataFrame:
    snap = load_offline_snapshot(snapshot_path)
    return pd.DataFrame(snap["audit_log"])
