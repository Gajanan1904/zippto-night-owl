"""Resilient data access service supporting live Neon PostgreSQL with automatic offline fallback."""

from __future__ import annotations

import logging
import os
from typing import Any, Callable, TypeVar

import pandas as pd
import streamlit as st
from sqlalchemy.engine import Engine

from config.settings import get_settings
from src.analytics.city_analysis import get_city_daily_trends, get_city_scorecard
from src.analytics.customer_analysis import (
    get_customer_segment_summary,
    get_night_frequency_distribution,
)
from src.analytics.experiment_analysis import run_experiment_statistical_analysis
from src.analytics.hourly_analysis import get_hourly_city_matrix, get_hourly_operations
from src.analytics.mandatory_questions import compute_mandatory_questions_from_db
from src.analytics.store_analysis import get_store_night_hour_zeros, get_store_performance
from src.database.connection import get_engine, test_connection
from src.database.repositories import query_dataframe
from src.insights.discovery import (
    get_basket_negative_margin_diagnostics,
    get_city_experiment_breakdown,
    get_delay_vs_refund_check,
    get_weekly_night_trajectory,
)
from src.insights.recommendations import generate_evidence_based_recommendations
from streamlit_app.services import offline_fallback

logger = logging.getLogger("night_owl.streamlit.data_service")

T = TypeVar("T")


@st.cache_resource
def get_db_engine() -> Engine:
    """Cached SQLAlchemy engine for read-only dashboard queries."""
    settings = get_settings()
    return get_engine(settings.db)


@st.cache_data(ttl=20, show_spinner=False)
def _probe_db_health_cached() -> tuple[bool, str]:
    """Probe PostgreSQL/Neon availability with short TTL so outage recovery is automatic."""
    settings = get_settings()
    if not settings.db.is_configured:
        return False, "No DATABASE_URL or PG_PASSWORD configured; using aggregate offline demo snapshot."
    ok = test_connection(settings.db, retries=2)
    if not ok:
        target_label = (
            "configured cloud PostgreSQL / Neon warehouse"
            if settings.db.database_url or (settings.db.host not in ("localhost", "127.0.0.1"))
            else f"{settings.db.host}:{settings.db.port}/{settings.db.database}"
        )
        return False, f"Cannot reach {target_label}; switched to aggregate offline demo mode."
    return True, "Connected to PostgreSQL analytical warehouse (Live)."


def check_db_health() -> tuple[bool, str]:
    """Verify PostgreSQL availability cleanly for sidebar status."""
    if os.getenv("NIGHT_OWL_FORCE_OFFLINE", "").lower() == "true":
        return False, "DEMO / OFFLINE MODE forced via NIGHT_OWL_FORCE_OFFLINE."
    return _probe_db_health_cached()


def resolve_warehouse_mode() -> tuple[str, str]:
    """Return ('live' | 'offline', user-facing status message), respecting transient runtime errors."""
    if os.getenv("NIGHT_OWL_FORCE_OFFLINE", "").lower() == "true":
        return "offline", "DEMO / OFFLINE MODE (forced aggregate fallback for outage testing)."
    if hasattr(st, "session_state") and st.session_state.get("night_owl_runtime_offline"):
        return "offline", "DEMO / OFFLINE MODE: Neon connection interrupted mid-session; showing verified aggregate fallback."
    ok, msg = _probe_db_health_cached()
    return ("live", msg) if ok else ("offline", msg)


def _fetch_resilient(live_fn: Callable[[], T], offline_fn: Callable[[], T]) -> T:
    """Execute live warehouse query and automatically fall back to aggregate snapshot on failure."""
    mode, _ = resolve_warehouse_mode()
    if mode == "offline":
        return offline_fn()
    try:
        return live_fn()
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "Live warehouse query failed (%s); falling back to aggregate offline snapshot.",
            type(exc).__name__,
        )
        _probe_db_health_cached.clear()
        if hasattr(st, "session_state"):
            st.session_state["night_owl_runtime_offline"] = True
        return offline_fn()


@st.cache_data(ttl=300, show_spinner=False)
def _live_executive_kpis() -> pd.DataFrame:
    return query_dataframe(
        get_db_engine(), "SELECT * FROM reporting.v_executive_kpis ORDER BY day_part DESC;"
    )


def load_executive_kpis() -> pd.DataFrame:
    return _fetch_resilient(_live_executive_kpis, offline_fallback.offline_executive_kpis)


@st.cache_data(ttl=300, show_spinner=False)
def _live_waterfall_data() -> pd.DataFrame:
    return query_dataframe(get_db_engine(), "SELECT * FROM reporting.v_unit_economics_waterfall;")


def load_waterfall_data() -> pd.DataFrame:
    return _fetch_resilient(_live_waterfall_data, offline_fallback.offline_waterfall_data)


@st.cache_data(ttl=300, show_spinner=False)
def _live_mandatory_questions():
    settings = get_settings()
    return compute_mandatory_questions_from_db(
        get_db_engine(),
        gold_dir=settings.gold_data_dir,
        processed_dir=settings.processed_data_dir,
    )


def load_mandatory_questions():
    return _fetch_resilient(_live_mandatory_questions, offline_fallback.offline_mandatory_questions)


@st.cache_data(ttl=300, show_spinner=False)
def _live_stores_metadata() -> pd.DataFrame:
    return query_dataframe(
        get_db_engine(),
        "SELECT store_id, city, night_enabled FROM analytics.stores ORDER BY city, store_id;",
    )


def load_stores_metadata() -> pd.DataFrame:
    return _fetch_resilient(_live_stores_metadata, offline_fallback.offline_stores_metadata)


@st.cache_data(ttl=300, show_spinner=False)
def _live_hourly_operations(
    cities: tuple[str, ...] | None = None,
    store_ids: tuple[str, ...] | None = None,
    night_only: bool = True,
) -> pd.DataFrame:
    return get_hourly_operations(
        get_db_engine(),
        cities=list(cities) if cities else None,
        store_ids=list(store_ids) if store_ids else None,
        night_only=night_only,
    )


def load_hourly_operations(
    cities: tuple[str, ...] | None = None,
    store_ids: tuple[str, ...] | None = None,
    night_only: bool = True,
) -> pd.DataFrame:
    return _fetch_resilient(
        lambda: _live_hourly_operations(cities=cities, store_ids=store_ids, night_only=night_only),
        lambda: offline_fallback.offline_hourly_operations(
            cities=cities, store_ids=store_ids, night_only=night_only
        ),
    )


@st.cache_data(ttl=300, show_spinner=False)
def _live_hourly_city_matrix(night_only: bool = True) -> pd.DataFrame:
    return get_hourly_city_matrix(get_db_engine(), night_only=night_only)


def load_hourly_city_matrix(night_only: bool = True) -> pd.DataFrame:
    return _fetch_resilient(
        lambda: _live_hourly_city_matrix(night_only=night_only),
        lambda: offline_fallback.offline_hourly_city_matrix(night_only=night_only),
    )


@st.cache_data(ttl=300, show_spinner=False)
def _live_city_scorecard() -> pd.DataFrame:
    return get_city_scorecard(get_db_engine())


def load_city_scorecard() -> pd.DataFrame:
    return _fetch_resilient(_live_city_scorecard, offline_fallback.offline_city_scorecard)


@st.cache_data(ttl=300, show_spinner=False)
def _live_city_daily_trends(city: str | None = None) -> pd.DataFrame:
    return get_city_daily_trends(get_db_engine(), city=city)


def load_city_daily_trends(city: str | None = None) -> pd.DataFrame:
    return _fetch_resilient(
        lambda: _live_city_daily_trends(city=city),
        lambda: offline_fallback.offline_city_daily_trends(city=city),
    )


@st.cache_data(ttl=300, show_spinner=False)
def _live_store_performance(city: str | None = None) -> pd.DataFrame:
    return get_store_performance(get_db_engine(), city=city)


def load_store_performance(city: str | None = None) -> pd.DataFrame:
    return _fetch_resilient(
        lambda: _live_store_performance(city=city),
        lambda: offline_fallback.offline_store_performance(city=city),
    )


@st.cache_data(ttl=300, show_spinner=False)
def _live_store_night_hour_zeros() -> pd.DataFrame:
    return get_store_night_hour_zeros(get_db_engine())


def load_store_night_hour_zeros() -> pd.DataFrame:
    return _fetch_resilient(
        _live_store_night_hour_zeros, offline_fallback.offline_store_night_hour_zeros
    )


@st.cache_data(ttl=300, show_spinner=False)
def _live_customer_segments(city: str | None = None) -> pd.DataFrame:
    return get_customer_segment_summary(get_db_engine(), city=city)


def load_customer_segments(city: str | None = None) -> pd.DataFrame:
    return _fetch_resilient(
        lambda: _live_customer_segments(city=city),
        lambda: offline_fallback.offline_customer_segments(city=city),
    )


@st.cache_data(ttl=300, show_spinner=False)
def _live_night_frequency_dist(city: str | None = None) -> pd.DataFrame:
    return get_night_frequency_distribution(get_db_engine(), city=city)


def load_night_frequency_dist(city: str | None = None) -> pd.DataFrame:
    return _fetch_resilient(
        lambda: _live_night_frequency_dist(city=city),
        lambda: offline_fallback.offline_night_frequency_dist(city=city),
    )


@st.cache_data(ttl=300, show_spinner=False)
def _live_experiment_analysis() -> dict[str, Any]:
    return run_experiment_statistical_analysis(get_db_engine())


def load_experiment_analysis() -> dict[str, Any]:
    return _fetch_resilient(_live_experiment_analysis, offline_fallback.offline_experiment_analysis)


@st.cache_data(ttl=300, show_spinner=False)
def _live_basket_diagnostics() -> pd.DataFrame:
    return get_basket_negative_margin_diagnostics(get_db_engine())


def load_basket_diagnostics() -> pd.DataFrame:
    return _fetch_resilient(_live_basket_diagnostics, offline_fallback.offline_basket_diagnostics)


@st.cache_data(ttl=300, show_spinner=False)
def _live_delay_vs_refund() -> pd.DataFrame:
    return get_delay_vs_refund_check(get_db_engine())


def load_delay_vs_refund() -> pd.DataFrame:
    return _fetch_resilient(_live_delay_vs_refund, offline_fallback.offline_delay_vs_refund)


@st.cache_data(ttl=300, show_spinner=False)
def _live_weekly_trajectory() -> pd.DataFrame:
    return get_weekly_night_trajectory(get_db_engine())


def load_weekly_trajectory() -> pd.DataFrame:
    return _fetch_resilient(_live_weekly_trajectory, offline_fallback.offline_weekly_trajectory)


@st.cache_data(ttl=300, show_spinner=False)
def _live_city_experiment_breakdown() -> pd.DataFrame:
    return get_city_experiment_breakdown(get_db_engine())


def load_city_experiment_breakdown() -> pd.DataFrame:
    return _fetch_resilient(
        _live_city_experiment_breakdown, offline_fallback.offline_city_experiment_breakdown
    )


@st.cache_data(ttl=300, show_spinner=False)
def _live_recommendations():
    return generate_evidence_based_recommendations(get_db_engine())


def load_recommendations():
    return _fetch_resilient(_live_recommendations, offline_fallback.offline_recommendations)


@st.cache_data(ttl=300, show_spinner=False)
def _live_audit_log() -> pd.DataFrame:
    return query_dataframe(
        get_db_engine(),
        """
        SELECT stage_name, source_table, original_row_count, processed_row_count,
               removed_row_count, removal_reason, validation_result, recorded_at_ist
        FROM staging.etl_audit_log
        ORDER BY audit_id;
        """,
    )


def load_audit_log() -> pd.DataFrame:
    return _fetch_resilient(_live_audit_log, offline_fallback.offline_audit_log)
