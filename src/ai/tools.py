"""Read-only allowlisted analytical tools wrapping verified NIGHT OWL services."""

from __future__ import annotations

import copy
import json
import math
import re
import threading
import time
from dataclasses import asdict
from typing import Any, Callable

import pandas as pd

from src.utils.constants import CANONICAL_CITIES, CITY_STANDARDIZATION_MAP
from streamlit_app.services.data_service import (
    load_audit_log,
    load_basket_diagnostics,
    load_city_daily_trends,
    load_city_experiment_breakdown,
    load_city_scorecard,
    load_customer_segments,
    load_delay_vs_refund,
    load_executive_kpis,
    load_experiment_analysis,
    load_hourly_city_matrix,
    load_hourly_operations,
    load_mandatory_questions,
    load_night_frequency_dist,
    load_recommendations,
    load_store_night_hour_zeros,
    load_store_performance,
    load_stores_metadata,
    load_waterfall_data,
    load_weekly_trajectory,
    resolve_warehouse_mode,
)
from streamlit_app.services.simulator_service import (
    ScenarioAssumptions,
    build_baseline_from_city_row,
    simulate_scenario,
)

_STORE_ID_RE = re.compile(r"^[A-Z0-9]{4,10}$")
_QUESTION_ID_RE = re.compile(r"^Q(1[0-2]|[1-9])$")

_PRESET_ALIASES: dict[str, str] = {
    "baseline": "Current Observed Baseline",
    "current": "Current Observed Baseline",
    "reinstate_25_fee": "Reinstate ₹25 Delivery Fee (Volume Held Fixed)",
    "reinstate_fee": "Reinstate ₹25 Delivery Fee (Volume Held Fixed)",
    "consolidate_hyd_gur_2_stores": "Consolidate HYD & GUR to 2 Night Stores Each (-4 Stores, Volume Fixed)",
    "consolidate_stores": "Consolidate HYD & GUR to 2 Night Stores Each (-4 Stores, Volume Fixed)",
    "combined_cfo_turnaround": "Combined CFO Turnaround (₹25 Fee + 12 Night Stores + Zero Promo Stacking)",
    "cfo_turnaround": "Combined CFO Turnaround (₹25 Fee + 12 Night Stores + Zero Promo Stacking)",
    "turnaround": "Combined CFO Turnaround (₹25 Fee + 12 Night Stores + Zero Promo Stacking)",
}


class ToolValidationError(ValueError):
    """Raised when an AI tool call specifies invalid or out-of-policy arguments."""


_CACHE_TTL_SECONDS = 300.0
_CACHE_LOCK = threading.Lock()
# Read-only cache strictly excludes scenario simulations so parameter-specific what-if outputs never leak.
_NON_CACHEABLE_TOOLS = frozenset({"simulate_what_if_scenario"})
_READONLY_TOOL_CACHE: dict[tuple[str, str, str], tuple[float, dict[str, Any]]] = {}
_STORE_METADATA_CACHE: dict[str, tuple[float, set[str]]] = {}


def clear_tool_cache() -> None:
    """Clear read-only analytical tool and store-metadata caches (safe for tests and refreshes)."""
    with _CACHE_LOCK:
        _READONLY_TOOL_CACHE.clear()
        _STORE_METADATA_CACHE.clear()


def _clean_value(val: Any) -> Any:
    """Convert pandas/numpy scalars safely into pure JSON primitives."""
    if val is None or (isinstance(val, float) and (math.isnan(val) or math.isinf(val))):
        return None
    if pd.isna(val):
        return None
    if hasattr(val, "item"):
        return val.item()
    if hasattr(val, "isoformat"):
        return val.isoformat()
    return val


def _df_to_records(df: pd.DataFrame, limit: int = 50) -> list[dict[str, Any]]:
    if df is None or df.empty:
        return []
    sub = df.head(limit)
    return [
        {str(k): _clean_value(v) for k, v in row.items()}
        for row in sub.to_dict(orient="records")
    ]


def validate_city(city: str | None) -> str | None:
    if city is None or str(city).strip() == "":
        return None
    raw = str(city).strip().lower()
    if raw in ("all", "all cities", "overall", "india"):
        return None
    canonical = CITY_STANDARDIZATION_MAP.get(raw)
    if canonical is None:
        raise ToolValidationError(
            f"Unsupported city '{city}'. Valid cities are: {', '.join(CANONICAL_CITIES)} (or null for all)."
        )
    return canonical


def validate_store_id(store_id: str | None) -> str | None:
    if store_id is None or str(store_id).strip() == "":
        return None
    clean = str(store_id).strip().upper()
    if not _STORE_ID_RE.match(clean):
        raise ToolValidationError(f"Invalid store_id format '{store_id}'.")
    mode = _source_mode_label()
    now = time.monotonic()
    valid_stores: set[str] | None = None
    with _CACHE_LOCK:
        cached = _STORE_METADATA_CACHE.get(mode)
        if cached and (now - cached[0]) < _CACHE_TTL_SECONDS:
            valid_stores = cached[1]
    if valid_stores is None:
        valid_stores = set(load_stores_metadata()["store_id"].astype(str).tolist())
        with _CACHE_LOCK:
            _STORE_METADATA_CACHE[mode] = (now, valid_stores)
    if clean not in valid_stores:
        raise ToolValidationError(f"Unknown store_id '{clean}'. Available stores: {sorted(valid_stores)}")
    return clean


def validate_question_ids(question_ids: list[str] | None) -> list[str] | None:
    if not question_ids:
        return None
    normalized: list[str] = []
    for qid in question_ids:
        clean = str(qid).strip().upper()
        if not _QUESTION_ID_RE.match(clean):
            raise ToolValidationError(f"Invalid question_id '{qid}'. Must be Q1 through Q12.")
        if clean not in normalized:
            normalized.append(clean)
    return normalized


def _validate_bounded_float(name: str, value: Any, low: float, high: float) -> float | None:
    if value is None:
        return None
    try:
        num = float(value)
    except (TypeError, ValueError) as exc:
        raise ToolValidationError(f"Parameter '{name}' must be numeric.") from exc
    if math.isnan(num) or math.isinf(num) or num < low or num > high:
        raise ToolValidationError(f"Parameter '{name}' ({num}) must be within [{low}, {high}].")
    return num


def _validate_bounded_int(name: str, value: Any, low: int, high: int) -> int | None:
    if value is None:
        return None
    try:
        num = int(value)
    except (TypeError, ValueError) as exc:
        raise ToolValidationError(f"Parameter '{name}' must be an integer.") from exc
    if num < low or num > high:
        raise ToolValidationError(f"Parameter '{name}' ({num}) must be within [{low}, {high}].")
    return num


def _source_mode_label() -> str:
    mode, _ = resolve_warehouse_mode()
    return "offline_aggregate_snapshot" if mode == "offline" else "live_postgresql"


def tool_get_executive_summary(
    include_waterfall: bool = True,
    question_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Tool 1: Executive Night vs Day KPIs, waterfall economics, and Q1-Q12 answers."""
    valid_qids = validate_question_ids(question_ids)
    kpis_df = load_executive_kpis()
    mq_list = load_mandatory_questions()
    if valid_qids:
        questions_payload = [
            {
                "question_id": q.question_id,
                "title": q.title,
                "result_summary": q.result_summary,
                "validation_note": q.validation_note,
                "rows": _df_to_records(q.data, limit=20),
            }
            for q in mq_list
            if q.question_id in valid_qids
        ]
    else:
        questions_payload = [
            {
                "question_id": q.question_id,
                "title": q.title,
                "result_summary": q.result_summary,
            }
            for q in mq_list
        ]

    payload: dict[str, Any] = {
        "tool_name": "get_executive_summary",
        "data_source_mode": _source_mode_label(),
        "epistemic_label": "OBSERVED HISTORICAL",
        "executive_kpis": _df_to_records(kpis_df, limit=10),
        "mandatory_questions": questions_payload,
        "metric_definitions": [
            "Night = [00:00, 04:00) IST on/after 2026-09-28 (8 weeks / 56 nights, DELIVERED non-test deduplicated orders).",
            "Net Revenue = 22% * (GMV - Discount) + Delivery Fee.",
            "Contribution = Net Revenue - Rider Payout - Packaging (₹7/order) - Fixed Night Store Cost (₹2,300/store-night across 16 night stores = ₹2,060,800).",
        ],
        "assumptions": ["Day orders receive ₹0 night-store fixed cost; business metrics exclude cancelled orders and QA test orders."],
        "limitations": ["Corporate overhead, central marketing, and day store leases are excluded from contribution margin."],
    }
    if include_waterfall:
        payload["unit_economics_waterfall"] = _df_to_records(load_waterfall_data(), limit=20)
    return payload


def tool_get_city_performance(
    city: str | None = None,
    include_weekly_summary: bool = False,
) -> dict[str, Any]:
    """Tool 2: City scorecard (Night vs Day) and optional post-launch weekly trajectory."""
    canonical_city = validate_city(city)
    scorecard = load_city_scorecard()
    if canonical_city:
        scorecard = scorecard[scorecard["city"] == canonical_city]

    payload: dict[str, Any] = {
        "tool_name": "get_city_performance",
        "data_source_mode": _source_mode_label(),
        "epistemic_label": "OBSERVED HISTORICAL",
        "city_filter": canonical_city or "All Cities",
        "city_scorecard": _df_to_records(scorecard, limit=20),
        "metric_definitions": [
            "Each city operates 4 night-enabled stores × 56 nights = 224 store-nights (₹515,200 fixed night cost per city).",
            "Refund Rate = Refunded GMV attributed to original order city & timestamp / Gross GMV.",
        ],
        "assumptions": ["Each city absorbs its 4 night-enabled stores' fixed night operating costs equally across 56 nights."],
        "limitations": ["Store geospatial catchment overlap distances are unavailable in the dataset."],
    }
    if include_weekly_summary:
        trends = load_city_daily_trends(city=canonical_city)
        post = trends[trends["since_launch"] == True]  # noqa: E712
        weekly = (
            post.groupby(["week_number", "day_part"], as_index=False)
            .agg(
                delivered_orders=("delivered_orders", "sum"),
                net_gmv=("net_gmv", "sum"),
                total_contribution=("total_contribution", "sum"),
            )
            .sort_values(["week_number", "day_part"])
        )
        payload["weekly_trends"] = _df_to_records(weekly, limit=30)
    return payload


def _summarize_zero_order_gaps(zeros: pd.DataFrame) -> dict[str, Any]:
    """Summarize pre-aggregated (hour_ist, city) store-night-hour zero-order gap metrics concisely."""
    if zeros is None or zeros.empty:
        return {"total_zero_order_store_night_hours": 0, "gaps_by_hour": [], "gaps_by_city": {}}

    gap_col = "zero_order_store_night_hours" if "zero_order_store_night_hours" in zeros.columns else None
    total_gaps = int(zeros[gap_col].sum()) if gap_col else int(len(zeros))

    by_hour: list[dict[str, Any]] = []
    if "hour_ist" in zeros.columns:
        for hr, grp in zeros.groupby("hour_ist"):
            hr_gaps = int(grp[gap_col].sum()) if gap_col else int(len(grp))
            if "city" in grp.columns and gap_col:
                city_counts = {
                    str(r["city"]): int(r[gap_col])
                    for _, r in grp.iterrows()
                    if int(r[gap_col]) > 0
                }
            else:
                city_counts = {}
            by_hour.append({"hour_ist": int(hr), "gap_count": hr_gaps, "by_city": city_counts})
        by_hour.sort(key=lambda r: r["hour_ist"])

    if "city" in zeros.columns and gap_col:
        gaps_by_city = {str(k): int(v) for k, v in zeros.groupby("city")[gap_col].sum().items()}
    else:
        gaps_by_city = {}

    return {
        "total_zero_order_store_night_hours": total_gaps,
        "gaps_by_hour": by_hour,
        "gaps_by_city": gaps_by_city,
    }


def tool_get_hourly_operations(
    city: str | None = None,
    store_id: str | None = None,
    night_only: bool = True,
) -> dict[str, Any]:
    """Tool 3: Hourly volume, rider payout, variable/allocated contribution, SLA, and zero-order gaps."""
    canonical_city = validate_city(city)
    valid_store = validate_store_id(store_id)
    cities_arg = (canonical_city,) if canonical_city else None
    stores_arg = (valid_store,) if valid_store else None
    hourly = load_hourly_operations(cities=cities_arg, store_ids=stores_arg, night_only=bool(night_only))

    # Avoid loading redundant cross-city matrix when caller already scoped to a single city or store
    matrix_records: list[dict[str, Any]] = []
    if canonical_city is None and valid_store is None:
        matrix = load_hourly_city_matrix(night_only=bool(night_only))
        matrix_records = _df_to_records(matrix, limit=16 if night_only else 24)

    zeros = load_store_night_hour_zeros()
    if canonical_city and not zeros.empty and "city" in zeros.columns:
        zeros = zeros[zeros["city"] == canonical_city]
    if valid_store and not zeros.empty and "store_id" in zeros.columns:
        zeros = zeros[zeros["store_id"] == valid_store]

    return {
        "tool_name": "get_hourly_operations",
        "data_source_mode": _source_mode_label(),
        "epistemic_label": "OBSERVED HISTORICAL",
        "filters": {"city": canonical_city or "All Cities", "store_id": valid_store, "night_only": bool(night_only)},
        "hourly_summary": _df_to_records(hourly, limit=24),
        "city_hour_matrix": matrix_records,
        "zero_order_store_night_hour_gaps": _summarize_zero_order_gaps(zeros),
        "metric_definitions": [
            "Hourly rider payout = ₹58 for IST hours 0–3, ₹42 for hours 4–5 & 22–23, ₹34 for hours 6–21.",
            "Night SLA threshold = 15 promised minutes; Day SLA = 10 minutes.",
        ],
        "assumptions": ["Night fixed store cost (₹2,300/night) is allocated proportionally across night hours in hourly rollups."],
        "limitations": ["Dataset does not break down ₹2,300/store-night into fixed rent vs hourly variable shift utilities."],
    }


def tool_get_store_breakeven_utilization(city: str | None = None) -> dict[str, Any]:
    """Tool 4: Store-level night utilization, zero-order nights, fixed cost, and break-even orders/night."""
    canonical_city = validate_city(city)
    df = load_store_performance(city=canonical_city)
    return {
        "tool_name": "get_store_breakeven_utilization",
        "data_source_mode": _source_mode_label(),
        "epistemic_label": "OBSERVED HISTORICAL",
        "city_filter": canonical_city or "All Cities",
        "store_performance": _df_to_records(df, limit=20),
        "metric_definitions": [
            "Includes all 16 night-enabled stores × 56 nights = 896 store-nights (including 0-order store-nights).",
            "Break-even orders/store-night = ₹2,300 / variable_contribution_per_order (47.2 at fleet average ₹48.71).",
        ],
        "assumptions": ["All 16 night-enabled dark stores incur ₹2,300 per active calendar night regardless of order count."],
        "limitations": ["Delivery distance/catchment coordinates are absent; SLA latency under hub consolidation must be piloted."],
    }


def tool_get_customer_segments_and_retention(city: str | None = None) -> dict[str, Any]:
    """Tool 5: Aggregate customer overlap segments and night repeat frequency distribution (zero PII)."""
    canonical_city = validate_city(city)
    seg_df = load_customer_segments(city=canonical_city)
    freq_df = load_night_frequency_dist(city=canonical_city)
    return {
        "tool_name": "get_customer_segments_and_retention",
        "data_source_mode": _source_mode_label(),
        "epistemic_label": "OBSERVED HISTORICAL",
        "city_filter": canonical_city or "All Cities",
        "customer_segments": _df_to_records(seg_df, limit=10),
        "night_order_frequency_distribution": _df_to_records(freq_df, limit=20),
        "metric_definitions": [
            "Night repeat rate = % of customers with >=1 post-launch night order who placed >=2 night orders (85.72% overall).",
            "All figures strictly anonymized aggregate cohorts across the 42,000-customer universe.",
        ],
        "assumptions": ["Customers with 0 night orders remain in the Inactive or Day-Only denominators."],
        "limitations": ["No customer demographic covariates (age, income) or NPS ratings exist in the dataset."],
    }


def tool_get_experiment_analysis(include_city_breakdown: bool = True) -> dict[str, Any]:
    """Tool 6: ITT experiment evaluation, Welch/bootstrap CIs, MDE, and exploratory TOST sensitivity."""
    exp = load_experiment_analysis()
    payload: dict[str, Any] = {
        "tool_name": "get_experiment_analysis",
        "data_source_mode": _source_mode_label(),
        "epistemic_label": "EXPERIMENT ITT",
        "itt_summary": _df_to_records(exp["itt_summary"], limit=5),
        "order_unit_economics": _df_to_records(exp["order_unit_economics"], limit=5),
        "statistical_tests": exp["tests"],
        "metric_definitions": [
            "Intention-to-Treat (ITT) denominator includes all 42,000 originally assigned users (21,098 free_delivery; 20,902 control), retaining zero-order users.",
            "95% CIs report exact Welch-Satterthwaite t intervals AND deterministic 2,000-replicate percentile bootstrap CIs (seed=42).",
            "80%-power MDE computed via two-sample normal approximation using observed group variances at alpha=0.05.",
        ],
        "assumptions": ["Assignment occurred on 2026-09-28 with randomization compliance over the 8-week post-launch period."],
        "limitations": [
            "CRITICAL: Day-order diff (+0.0326, Welch p = 0.2752, Welch 95% CI [-0.0260, +0.0912], bootstrap CI [-0.0253, +0.0893], 80%-power MDE ±0.0838 / ±2.45%) is a failure to reject equal day rates — NOT proof of zero cannibalization.",
            "TOST equivalence checks (±0.05, ±0.10, ±0.15) are exploratory post-hoc sensitivity bounds (no equivalence margin was pre-registered).",
            "Only ₹0 vs ₹25 delivery fee was randomized; intermediate fee tiers or MOV thresholds (e.g. ₹10, ₹15, MOV ₹499) lack direct causal elasticity estimates.",
        ],
    }
    if include_city_breakdown:
        payload["city_experiment_breakdown"] = _df_to_records(load_city_experiment_breakdown(), limit=15)
    return payload


def tool_get_margin_and_refund_diagnostics() -> dict[str, Any]:
    """Tool 7: Negative-margin basket diagnostics, promo stacking, delay-vs-refund check, and weekly trajectory."""
    return {
        "tool_name": "get_margin_and_refund_diagnostics",
        "data_source_mode": _source_mode_label(),
        "epistemic_label": "OBSERVED HISTORICAL",
        "basket_negative_margin_diagnostics": _df_to_records(load_basket_diagnostics(), limit=10),
        "delay_vs_refund_check": _df_to_records(load_delay_vs_refund(), limit=10),
        "weekly_night_trajectory": _df_to_records(load_weekly_trajectory(), limit=16),
        "metric_definitions": [
            "At ₹0 delivery fee, ₹58 rider + ₹7 packaging (₹65 variable cost), and 22% margin, orders with (GMV - Discount) < ₹295.45 generate negative variable contribution.",
            "Refund rate attributes refunds to the original order's timestamp and city (preventing 4,303 boundary misclassifications).",
        ],
        "assumptions": ["Refund rows adjust Net GMV; standard cost-sheet Q6 formula measures gross margin on (GMV - Discount)."],
        "limitations": ["Specific SKU damage/stockout refund reason codes are absent; late delivery was empirically refuted as primary refund cause (4.40% late vs 4.68% on-time refunded)."],
    }


def tool_get_management_recommendations(include_audit_log: bool = False) -> dict[str, Any]:
    """Tool 8: Evidence-based P0/P1/P2 recommendations and optional ETL data quality audit log."""
    recs = [asdict(r) for r in load_recommendations()]
    payload: dict[str, Any] = {
        "tool_name": "get_management_recommendations",
        "data_source_mode": _source_mode_label(),
        "epistemic_label": "OBSERVED HISTORICAL",
        "recommendations": recs,
        "metric_definitions": ["Prioritized recommendations derived strictly from observed unit economics, ITT results, and break-even thresholds."],
        "assumptions": ["Estimated savings assume demand retention under phased pilot monitoring."],
        "limitations": ["Exact price elasticity across MOV tiers and store-closure customer spill rates require live A/B pilots."],
    }
    if include_audit_log:
        payload["etl_audit_log"] = _df_to_records(load_audit_log(), limit=20)
    return payload


def tool_simulate_what_if_scenario(
    scope: str = "All Cities",
    preset: str | None = None,
    delivery_fee: float | None = None,
    delivery_fee_delta: float | None = None,
    discount_amount: float | None = None,
    active_stores: int | None = None,
    aov: float | None = None,
    order_volume_pct: float = 100.0,
) -> dict[str, Any]:
    """Tool 9: Deterministic What-If operational & pricing scenario simulator."""
    clean_scope = validate_city(scope) or "All Cities"
    city_df = load_city_scorecard()
    baseline = build_baseline_from_city_row(city_df, selected_scope=clean_scope)

    preset_name: str | None = None
    if preset:
        key = str(preset).strip().lower()
        preset_name = _PRESET_ALIASES.get(key)
        if preset_name is None:
            for alias_k, alias_v in _PRESET_ALIASES.items():
                if key == alias_v.lower() or alias_k in key:
                    preset_name = alias_v
                    break
        if preset_name is None:
            raise ToolValidationError(
                f"Unknown preset '{preset}'. Valid options: baseline, reinstate_25_fee, consolidate_hyd_gur_2_stores, combined_cfo_turnaround."
            )

    target_fee = baseline.avg_delivery_fee
    target_discount = baseline.avg_discount
    target_stores = baseline.active_stores
    target_aov = baseline.aov

    if preset_name == "Reinstate ₹25 Delivery Fee (Volume Held Fixed)":
        target_fee = 25.0
    elif preset_name == "Consolidate HYD & GUR to 2 Night Stores Each (-4 Stores, Volume Fixed)":
        if clean_scope == "All Cities":
            target_stores = 12
        elif clean_scope in ("Hyderabad", "Gurugram"):
            target_stores = 2
    elif preset_name == "Combined CFO Turnaround (₹25 Fee + 12 Night Stores + Zero Promo Stacking)":
        target_fee = 25.0
        target_discount = 5.0
        if clean_scope == "All Cities":
            target_stores = 12
        elif clean_scope in ("Hyderabad", "Gurugram"):
            target_stores = 2

    explicit_fee = _validate_bounded_float("delivery_fee", delivery_fee, 0.0, 100.0)
    fee_delta = _validate_bounded_float("delivery_fee_delta", delivery_fee_delta, -25.0, 75.0)
    explicit_disc = _validate_bounded_float("discount_amount", discount_amount, 0.0, 200.0)
    explicit_stores = _validate_bounded_int("active_stores", active_stores, 1, 32)
    explicit_aov = _validate_bounded_float("aov", aov, 200.0, 1500.0)
    vol_pct = _validate_bounded_float("order_volume_pct", order_volume_pct, 25.0, 200.0)
    assert vol_pct is not None

    if explicit_fee is not None:
        target_fee = explicit_fee
    elif fee_delta is not None:
        target_fee = max(0.0, min(100.0, target_fee + fee_delta))
    if explicit_disc is not None:
        target_discount = explicit_disc
    if explicit_stores is not None:
        target_stores = explicit_stores
    if explicit_aov is not None:
        target_aov = explicit_aov

    sim_orders = max(1, int(round(baseline.orders * (vol_pct / 100.0))))
    assumptions = ScenarioAssumptions(
        delivery_fee=target_fee,
        discount_amount=target_discount,
        rider_cost_per_order=baseline.rider_cost_per_order,
        packaging_cost_per_order=baseline.packaging_cost_per_order,
        night_store_cost_per_night=baseline.night_store_cost_per_night,
        active_stores=target_stores,
        order_volume=sim_orders,
        aov=target_aov,
    )
    comp = simulate_scenario(baseline, assumptions)

    return {
        "tool_name": "simulate_what_if_scenario",
        "data_source_mode": _source_mode_label(),
        "epistemic_label": "MODELLED ESTIMATE",
        "scope": clean_scope,
        "preset_applied": preset_name or "Custom Assumptions",
        "observed_baseline": {
            "orders": comp.baseline.orders,
            "active_stores": comp.baseline.active_stores,
            "avg_delivery_fee": round(comp.baseline.avg_delivery_fee, 2),
            "avg_discount": round(comp.baseline.avg_discount, 2),
            "aov": round(comp.baseline.aov, 2),
            "variable_contribution_per_order": round(comp.baseline.variable_contribution_per_order, 2),
            "total_contribution": round(comp.baseline.total_contribution, 2),
            "contribution_per_order": round(comp.baseline.contribution_per_order, 2),
            "breakeven_orders_per_store_night": round(comp.baseline.breakeven_orders_per_store_night, 2)
            if comp.baseline.breakeven_orders_per_store_night is not None
            else None,
        },
        "modelled_estimate": {
            "orders": comp.simulated.orders,
            "active_stores": comp.simulated.active_stores,
            "delivery_fee": round(comp.simulated.avg_delivery_fee, 2),
            "discount_amount": round(comp.simulated.avg_discount, 2),
            "aov": round(comp.simulated.aov, 2),
            "variable_contribution_per_order": round(comp.simulated.variable_contribution_per_order, 2),
            "total_contribution": round(comp.simulated.total_contribution, 2),
            "contribution_per_order": round(comp.simulated.contribution_per_order, 2),
            "breakeven_orders_per_store_night": round(comp.simulated.breakeven_orders_per_store_night, 2)
            if comp.simulated.breakeven_orders_per_store_night is not None
            else None,
            "breakeven_orders_total": round(comp.simulated.breakeven_orders_total, 0)
            if comp.simulated.breakeven_orders_total is not None
            else None,
        },
        "delta_vs_baseline": {
            "delta_contribution": round(comp.delta_contribution, 2),
            "delta_contribution_per_order": round(comp.delta_contribution_per_order, 2),
            "delta_variable_contribution": round(comp.delta_variable_contribution, 2),
            "delta_fixed_cost": round(comp.delta_fixed_cost, 2),
        },
        "breakdown": _df_to_records(comp.breakdown_df, limit=12),
        "metric_definitions": [
            "Modelled contribution = Orders * [0.22 * (AOV - Discount) + Delivery Fee - Rider Cost - Packaging] - (Active Stores * 56 nights * ₹2,300).",
        ],
        "assumptions": [
            f"Simulated order volume held at {vol_pct:.1f}% of observed baseline ({sim_orders:,} orders).",
            "Does NOT predict automatic demand elasticity; only binary ₹0 vs ₹25 fee randomization (+14.86% lift at ₹0) was tested historically.",
            "Simulator precision note: AI tool uses unrounded baseline AOV (₹475.07597 → ₹315,236.64 CFO Turnaround), while Page 5 UI AOV slider initializes at 2-decimal rounded ₹475.08 (→ ₹315,263; +₹26.00 rounding delta).",
        ],
        "limitations": ["Store consolidation assumptions do not endogenously model SLA latency shifts; monitor with live holdout pilots."],
    }


TOOL_REGISTRY: dict[str, dict[str, Any]] = {
    "get_executive_summary": {
        "handler": tool_get_executive_summary,
        "description": (
            "Fetch headline Night vs Day KPIs (316,981 delivered orders, night share, GMV, contribution, on-time %, refund %, "
            "repeat rate), unit economics waterfall, and Q1-Q12 mandatory business questions."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "include_waterfall": {
                    "type": "BOOLEAN",
                    "description": "Include 6-step unit economics waterfall table.",
                },
                "question_ids": {
                    "type": "ARRAY",
                    "items": {"type": "STRING"},
                    "description": "Optional list from Q1..Q12 to retrieve full query rows.",
                },
            },
        },
    },
    "get_city_performance": {
        "handler": tool_get_city_performance,
        "description": (
            "Fetch city-level Night vs Day profitability scorecard (Bengaluru, Mumbai, Gurugram, Hyderabad), fixed costs, "
            "refund rates, and optional post-launch weekly trajectory."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "city": {
                    "type": "STRING",
                    "description": "Optional city filter: Bengaluru, Mumbai, Gurugram, or Hyderabad.",
                },
                "include_weekly_summary": {
                    "type": "BOOLEAN",
                    "description": "Set true to include post-launch week-by-week order and contribution trajectory.",
                },
            },
        },
    },
    "get_hourly_operations": {
        "handler": tool_get_hourly_operations,
        "description": (
            "Fetch hourly order density, rider cost, variable and allocated contribution margin, on-time %, and zero-order "
            "store-night-hour gaps (default night hours 00:00-03:59 IST)."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "city": {"type": "STRING", "description": "Optional city filter."},
                "store_id": {"type": "STRING", "description": "Optional store ID e.g. SBEN00, SHYD01."},
                "night_only": {"type": "BOOLEAN", "description": "True for hours 0-3 IST; false for 24h view."},
            },
        },
    },
    "get_store_breakeven_utilization": {
        "handler": tool_get_store_breakeven_utilization,
        "description": (
            "Fetch all 16 night-enabled dark stores' utilization, zero-order store-nights, fixed cost (₹2,300/night), "
            "net contribution, and break-even orders/store-night."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "city": {"type": "STRING", "description": "Optional city filter."},
            },
        },
    },
    "get_customer_segments_and_retention": {
        "handler": tool_get_customer_segments_and_retention,
        "description": (
            "Fetch strictly aggregate customer cohort segments (Night + Day, Night Only, Day Only, Inactive) and "
            "night order frequency distributions without any customer PII."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "city": {"type": "STRING", "description": "Optional city filter."},
            },
        },
    },
    "get_experiment_analysis": {
        "handler": tool_get_experiment_analysis,
        "description": (
            "Fetch the 42,000-user free-delivery vs control ITT experiment metrics, Welch t-tests/df/CIs, 2,000-rep bootstrap "
            "CIs, 80%-power MDE, exploratory post-hoc TOST cannibalization sensitivity, and city×arm variable contribution."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "include_city_breakdown": {"type": "BOOLEAN", "description": "Include city × arm night contribution breakdown."},
            },
        },
    },
    "get_margin_and_refund_diagnostics": {
        "handler": tool_get_margin_and_refund_diagnostics,
        "description": (
            "Fetch negative variable-margin diagnostics (sub-₹295.45 baskets and promo stacking), delivery-delay vs refund "
            "cross-tabulation, and Weeks 9-16 trajectory."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {},
        },
    },
    "get_management_recommendations": {
        "handler": tool_get_management_recommendations,
        "description": (
            "Fetch the 5 prioritized CFO/Ops management recommendations (P0/P1/P2) and optional ETL pipeline data-quality audit log."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "include_audit_log": {"type": "BOOLEAN", "description": "Include Bronze-Silver-Gold ETL audit rows."},
            },
        },
    },
    "simulate_what_if_scenario": {
        "handler": tool_simulate_what_if_scenario,
        "description": (
            "Run the deterministic Scenario Simulator comparing Observed Baseline against modelled changes to delivery_fee, "
            "delivery_fee_delta (e.g. +10 INR), discount_amount, active_stores, aov, order_volume_pct, or named CFO presets."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "scope": {"type": "STRING", "description": "All Cities, Bengaluru, Mumbai, Gurugram, or Hyderabad."},
                "preset": {
                    "type": "STRING",
                    "description": "Optional preset: baseline, reinstate_25_fee, consolidate_hyd_gur_2_stores, or combined_cfo_turnaround.",
                },
                "delivery_fee": {"type": "NUMBER", "description": "Explicit average delivery fee in INR [0, 100]."},
                "delivery_fee_delta": {
                    "type": "NUMBER",
                    "description": "Relative INR adjustment to baseline delivery fee e.g. +10 for 'increase by ₹10'.",
                },
                "discount_amount": {"type": "NUMBER", "description": "Average discount per order in INR [0, 200]."},
                "active_stores": {"type": "INTEGER", "description": "Active night-enabled stores [1, 32]."},
                "aov": {"type": "NUMBER", "description": "Average order value in INR [200, 1500]."},
                "order_volume_pct": {"type": "NUMBER", "description": "Assumed volume % of baseline [25, 200], default 100."},
            },
        },
    },
}


def get_gemini_function_declarations() -> list[dict[str, Any]]:
    """Build Gemini v1beta `functionDeclarations` schema list for all 9 allowlisted tools."""
    return [
        {
            "name": name,
            "description": spec["description"],
            "parameters": spec["parameters"],
        }
        for name, spec in TOOL_REGISTRY.items()
    ]


def _openapi_to_jsonschema(schema: dict[str, Any]) -> dict[str, Any]:
    """Convert Gemini uppercase schema types to lowercase JSON Schema types for OpenAI tools."""
    converted: dict[str, Any] = {}
    for k, v in schema.items():
        if k == "type" and isinstance(v, str):
            converted[k] = v.lower()
        elif isinstance(v, dict):
            converted[k] = _openapi_to_jsonschema(v)
        else:
            converted[k] = v
    return converted


def get_openai_tools_schema() -> list[dict[str, Any]]:
    """Build OpenAI Chat Completions tool definitions mirroring TOOL_REGISTRY."""
    return [
        {
            "type": "function",
            "function": {
                "name": name,
                "description": spec["description"],
                "parameters": _openapi_to_jsonschema(spec["parameters"]),
            },
        }
        for name, spec in TOOL_REGISTRY.items()
    ]


def execute_allowlisted_tool(tool_name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Execute one allowlisted analytical tool with safe read-only caching (never caching scenario runs)."""
    if tool_name not in TOOL_REGISTRY:
        raise ToolValidationError(f"Tool '{tool_name}' is not in the allowlisted NIGHT OWL catalog.")
    handler: Callable[..., dict[str, Any]] = TOOL_REGISTRY[tool_name]["handler"]
    clean_args = dict(args or {})
    allowed_params = set(TOOL_REGISTRY[tool_name]["parameters"].get("properties", {}).keys())
    unknown = set(clean_args.keys()) - allowed_params
    if unknown:
        raise ToolValidationError(f"Unsupported parameters for '{tool_name}': {sorted(unknown)}")

    if tool_name in _NON_CACHEABLE_TOOLS:
        return handler(**clean_args)

    mode = _source_mode_label()
    cache_key = (mode, tool_name, json.dumps(clean_args, sort_keys=True, default=str))
    now = time.monotonic()
    with _CACHE_LOCK:
        cached = _READONLY_TOOL_CACHE.get(cache_key)
        if cached and (now - cached[0]) < _CACHE_TTL_SECONDS:
            return copy.deepcopy(cached[1])

    result = handler(**clean_args)
    with _CACHE_LOCK:
        _READONLY_TOOL_CACHE[cache_key] = (now, copy.deepcopy(result))
    return result
