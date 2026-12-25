"""Hourly night operations analytics (00:00-03:59 IST) and city/store filtering."""

from __future__ import annotations

import pandas as pd
from sqlalchemy.engine import Engine

from src.database.repositories import query_dataframe


def get_hourly_operations(
    engine: Engine,
    cities: list[str] | None = None,
    store_ids: list[str] | None = None,
    night_only: bool = True,
) -> pd.DataFrame:
    """Query hourly operational & profitability breakdown with optional city/store filters."""
    clauses = ["since_launch = TRUE"]
    params: dict = {}

    if night_only:
        clauses.append("is_night = TRUE")
    if cities:
        clauses.append("city_clean = ANY(:cities)")
        params["cities"] = cities
    if store_ids:
        clauses.append("store_id = ANY(:store_ids)")
        params["store_ids"] = store_ids

    where_sql = " AND ".join(clauses)
    sql = f"""
        SELECT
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
            ROUND(SUM(variable_contribution) / NULLIF(COUNT(*), 0), 2) AS var_contrib_per_order,
            ROUND(SUM(total_contribution) / NULLIF(COUNT(*), 0), 2) AS total_contrib_per_order,
            ROUND(COUNT(*) FILTER (WHERE is_on_time) * 100.0 / NULLIF(COUNT(*), 0), 2) AS on_time_pct,
            ROUND(AVG(gmv), 2) AS aov
        FROM analytics.order_profitability
        WHERE {where_sql}
        GROUP BY hour_ist, day_part, is_night
        ORDER BY hour_ist;
    """
    return query_dataframe(engine, sql, params)


def get_hourly_city_matrix(engine: Engine, night_only: bool = True) -> pd.DataFrame:
    """Fetch city × hour heatmap data from reporting view."""
    where_clause = "WHERE is_night = TRUE" if night_only else ""
    return query_dataframe(
        engine,
        f"""
        SELECT city, hour_ist, delivered_orders, gross_gmv, net_revenue,
               variable_contribution, total_contribution,
               variable_contribution_per_order, total_contribution_per_order, on_time_pct
        FROM reporting.v_hourly_night_operations
        {where_clause}
        ORDER BY city, hour_ist;
        """,
    )
