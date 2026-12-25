"""Customer retention, overlap, and order-frequency distribution analytics."""

from __future__ import annotations

import pandas as pd
from sqlalchemy.engine import Engine

from src.database.repositories import query_dataframe


def get_customer_segment_summary(engine: Engine, city: str | None = None) -> pd.DataFrame:
    """Compare Night+Day, Night-Only, Day-Only, and Inactive customer segments."""
    where_sql = "WHERE city = :city" if city else ""
    params = {"city": city} if city else {}
    return query_dataframe(
        engine,
        f"""
        SELECT
            customer_segment,
            COUNT(*) AS customers,
            ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 2) AS customer_share_pct,
            ROUND(AVG(pre_launch_orders), 2) AS avg_pre_launch_orders,
            ROUND(AVG(day_orders_since_launch), 2) AS avg_day_orders_since_launch,
            ROUND(AVG(night_orders_since_launch), 2) AS avg_night_orders_since_launch,
            SUM(night_orders_since_launch) AS total_night_orders,
            ROUND(SUM(night_gmv_since_launch), 2) AS total_night_gmv,
            ROUND(SUM(night_variable_contribution), 2) AS total_night_var_contrib
        FROM analytics.customer_metrics
        {where_sql}
        GROUP BY customer_segment
        ORDER BY customers DESC;
        """,
        params,
    )


def get_night_frequency_distribution(engine: Engine, city: str | None = None) -> pd.DataFrame:
    """Return distribution of night order counts among night-active customers."""
    where_sql = "WHERE is_night_active = TRUE"
    params = {}
    if city:
        where_sql += " AND city = :city"
        params["city"] = city
    return query_dataframe(
        engine,
        f"""
        SELECT
            night_orders_since_launch AS night_order_count,
            COUNT(*) AS customer_count,
            SUM(night_orders_since_launch) AS total_orders,
            ROUND(SUM(night_variable_contribution), 2) AS total_var_contrib
        FROM analytics.customer_metrics
        {where_sql}
        GROUP BY night_orders_since_launch
        ORDER BY night_orders_since_launch;
        """,
        params,
    )
