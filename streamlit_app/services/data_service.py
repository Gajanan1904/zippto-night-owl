"""Data access service layer for the NIGHT OWL Streamlit application."""

from __future__ import annotations

import logging
from typing import Any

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

logger = logging.getLogger("night_owl.streamlit.data_service")


@st.cache_resource
def get_db_engine() -> Engine:
    """Cached SQLAlchemy engine for read-only dashboard queries."""
    settings = get_settings()
    return get_engine(settings.db)


def check_db_health() -> tuple[bool, str]:
    """Verify PostgreSQL availability without crashing the UI."""
    settings = get_settings()
    if not settings.db.is_configured:
        return False, "Missing DATABASE_URL or PG_PASSWORD in .env configuration."
    ok = test_connection(settings.db)
    if not ok:
        target_label = (
            "configured cloud PostgreSQL / Neon warehouse"
            if settings.db.database_url or (settings.db.host not in ("localhost", "127.0.0.1"))
            else f"{settings.db.host}:{settings.db.port}/{settings.db.database}"
        )
        return False, f"Cannot connect to {target_label}. Verify credentials and SSL settings."
    return True, "Connected to PostgreSQL analytical warehouse."


@st.cache_data(ttl=300, show_spinner=False)
def load_executive_kpis() -> pd.DataFrame:
    engine = get_db_engine()
    return query_dataframe(engine, "SELECT * FROM reporting.v_executive_kpis ORDER BY day_part DESC;")


@st.cache_data(ttl=300, show_spinner=False)
def load_waterfall_data() -> pd.DataFrame:
    engine = get_db_engine()
    return query_dataframe(engine, "SELECT * FROM reporting.v_unit_economics_waterfall;")


@st.cache_data(ttl=300, show_spinner=False)
def load_mandatory_questions():
    settings = get_settings()
    engine = get_db_engine()
    return compute_mandatory_questions_from_db(
        engine, gold_dir=settings.gold_data_dir, processed_dir=settings.processed_data_dir
    )


@st.cache_data(ttl=300, show_spinner=False)
def load_stores_metadata() -> pd.DataFrame:
    engine = get_db_engine()
    return query_dataframe(
        engine,
        "SELECT store_id, city, night_enabled FROM analytics.stores ORDER BY city, store_id;",
    )


@st.cache_data(ttl=300, show_spinner=False)
def load_hourly_operations(
    cities: tuple[str, ...] | None = None,
    store_ids: tuple[str, ...] | None = None,
    night_only: bool = True,
) -> pd.DataFrame:
    engine = get_db_engine()
    return get_hourly_operations(
        engine,
        cities=list(cities) if cities else None,
        store_ids=list(store_ids) if store_ids else None,
        night_only=night_only,
    )


@st.cache_data(ttl=300, show_spinner=False)
def load_hourly_city_matrix(night_only: bool = True) -> pd.DataFrame:
    engine = get_db_engine()
    return get_hourly_city_matrix(engine, night_only=night_only)


@st.cache_data(ttl=300, show_spinner=False)
def load_city_scorecard() -> pd.DataFrame:
    engine = get_db_engine()
    return get_city_scorecard(engine)


@st.cache_data(ttl=300, show_spinner=False)
def load_city_daily_trends(city: str | None = None) -> pd.DataFrame:
    engine = get_db_engine()
    return get_city_daily_trends(engine, city=city)


@st.cache_data(ttl=300, show_spinner=False)
def load_store_performance(city: str | None = None) -> pd.DataFrame:
    engine = get_db_engine()
    return get_store_performance(engine, city=city)


@st.cache_data(ttl=300, show_spinner=False)
def load_store_night_hour_zeros() -> pd.DataFrame:
    engine = get_db_engine()
    return get_store_night_hour_zeros(engine)


@st.cache_data(ttl=300, show_spinner=False)
def load_customer_segments(city: str | None = None) -> pd.DataFrame:
    engine = get_db_engine()
    return get_customer_segment_summary(engine, city=city)


@st.cache_data(ttl=300, show_spinner=False)
def load_night_frequency_dist(city: str | None = None) -> pd.DataFrame:
    engine = get_db_engine()
    return get_night_frequency_distribution(engine, city=city)


@st.cache_data(ttl=300, show_spinner=False)
def load_experiment_analysis() -> dict[str, Any]:
    engine = get_db_engine()
    return run_experiment_statistical_analysis(engine)


@st.cache_data(ttl=300, show_spinner=False)
def load_basket_diagnostics() -> pd.DataFrame:
    engine = get_db_engine()
    return get_basket_negative_margin_diagnostics(engine)


@st.cache_data(ttl=300, show_spinner=False)
def load_delay_vs_refund() -> pd.DataFrame:
    engine = get_db_engine()
    return get_delay_vs_refund_check(engine)


@st.cache_data(ttl=300, show_spinner=False)
def load_weekly_trajectory() -> pd.DataFrame:
    engine = get_db_engine()
    return get_weekly_night_trajectory(engine)


@st.cache_data(ttl=300, show_spinner=False)
def load_city_experiment_breakdown() -> pd.DataFrame:
    engine = get_db_engine()
    return get_city_experiment_breakdown(engine)


@st.cache_data(ttl=300, show_spinner=False)
def load_recommendations():
    engine = get_db_engine()
    return generate_evidence_based_recommendations(engine)


@st.cache_data(ttl=300, show_spinner=False)
def load_audit_log() -> pd.DataFrame:
    engine = get_db_engine()
    return query_dataframe(
        engine,
        "SELECT stage_name, source_table, original_row_count, processed_row_count, removed_row_count, removal_reason, validation_result FROM staging.etl_audit_log ORDER BY audit_id;",
    )
