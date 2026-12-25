"""City-level profitability, daily trend, and operational quality analytics."""

from __future__ import annotations

import pandas as pd
from sqlalchemy.engine import Engine

from src.database.repositories import query_dataframe


def get_city_scorecard(engine: Engine) -> pd.DataFrame:
    """Return Night and Day performance by city."""
    return query_dataframe(
        engine,
        """
        SELECT *
        FROM reporting.v_city_performance
        ORDER BY is_night DESC, contribution_per_order DESC;
        """,
    )


def get_city_daily_trends(engine: Engine, city: str | None = None) -> pd.DataFrame:
    """Return daily Night vs Day order and contribution trends across all 16 weeks."""
    if city:
        return query_dataframe(
            engine,
            """
            SELECT *
            FROM reporting.v_daily_night_vs_day_trends
            WHERE city = :city
            ORDER BY order_date_ist, day_part;
            """,
            {"city": city},
        )
    return query_dataframe(
        engine,
        """
        SELECT
            order_date_ist,
            week_number,
            day_part,
            is_night,
            since_launch,
            SUM(delivered_orders) AS delivered_orders,
            ROUND(SUM(gross_gmv), 2) AS gross_gmv,
            ROUND(SUM(net_gmv), 2) AS net_gmv,
            ROUND(SUM(net_revenue), 2) AS net_revenue,
            ROUND(SUM(variable_contribution), 2) AS variable_contribution,
            ROUND(SUM(total_contribution), 2) AS total_contribution,
            ROUND(SUM(on_time_orders) * 100.0 / NULLIF(SUM(delivered_orders), 0), 2) AS on_time_pct
        FROM reporting.v_daily_night_vs_day_trends
        GROUP BY order_date_ist, week_number, day_part, is_night, since_launch
        ORDER BY order_date_ist, day_part;
        """,
    )
