"""Store-level night utilization, break-even analysis, and store-night-hour gaps."""

from __future__ import annotations

import pandas as pd
from sqlalchemy.engine import Engine

from src.database.repositories import query_dataframe


def get_store_performance(engine: Engine, city: str | None = None) -> pd.DataFrame:
    """Compute store-level night performance and break-even orders per night."""
    where_sql = "WHERE city = :city" if city else ""
    params = {"city": city} if city else {}
    return query_dataframe(
        engine,
        f"""
        SELECT
            store_id,
            city,
            COUNT(*) AS store_nights,
            COUNT(*) FILTER (WHERE is_zero_order_store_night) AS zero_order_store_nights,
            SUM(night_orders) AS total_night_orders,
            ROUND(AVG(night_orders), 2) AS avg_orders_per_night,
            MIN(night_orders) AS min_orders_per_night,
            MAX(night_orders) AS max_orders_per_night,
            ROUND(SUM(gross_gmv), 2) AS gross_gmv,
            ROUND(SUM(net_revenue), 2) AS net_revenue,
            ROUND(SUM(variable_contribution), 2) AS variable_contribution,
            ROUND(SUM(variable_contribution) / NULLIF(SUM(night_orders), 0), 2) AS var_contrib_per_order,
            ROUND(SUM(night_store_fixed_cost), 2) AS fixed_night_cost,
            ROUND(SUM(total_contribution), 2) AS total_contribution,
            ROUND(SUM(total_contribution) / NULLIF(SUM(night_orders), 0), 2) AS net_contrib_per_order,
            ROUND(SUM(on_time_orders) * 100.0 / NULLIF(SUM(night_orders), 0), 2) AS on_time_pct,
            CASE
                WHEN SUM(variable_contribution) > 0 AND SUM(night_orders) > 0
                THEN ROUND(2300.0 / (SUM(variable_contribution) / SUM(night_orders)), 1)
                ELSE NULL
            END AS breakeven_orders_per_night
        FROM reporting.v_store_night_utilization
        {where_sql}
        GROUP BY store_id, city
        ORDER BY total_contribution ASC;
        """,
        params,
    )


def get_store_night_hour_zeros(engine: Engine) -> pd.DataFrame:
    """Count store-night-hours (16 stores × 56 nights × 4 hours = 3,584) with zero orders."""
    return query_dataframe(
        engine,
        """
        WITH store_nights AS (
            SELECT DISTINCT store_id, city, night_date
            FROM analytics.store_night_economics
        ),
        night_hours AS (
            SELECT generate_series(0, 3) AS hour_ist
        ),
        grid AS (
            SELECT sn.store_id, sn.city, sn.night_date, nh.hour_ist
            FROM store_nights sn
            CROSS JOIN night_hours nh
        ),
        actuals AS (
            SELECT store_id, order_date_ist, hour_ist, COUNT(*) AS orders
            FROM analytics.order_profitability
            WHERE since_launch = TRUE AND is_night = TRUE
            GROUP BY store_id, order_date_ist, hour_ist
        )
        SELECT
            g.hour_ist,
            g.city,
            COUNT(*) AS total_store_night_hours,
            COUNT(*) FILTER (WHERE COALESCE(a.orders, 0) = 0) AS zero_order_store_night_hours,
            ROUND(AVG(COALESCE(a.orders, 0)), 2) AS avg_orders_per_store_hour
        FROM grid g
        LEFT JOIN actuals a
            ON g.store_id = a.store_id
           AND g.night_date = a.order_date_ist
           AND g.hour_ist = a.hour_ist
        GROUP BY g.hour_ist, g.city
        ORDER BY g.hour_ist, g.city;
        """,
    )
