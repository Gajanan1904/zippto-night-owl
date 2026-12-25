"""Data-verified insight discovery queries across hourly, store, basket, and customer dimensions."""

from __future__ import annotations

import pandas as pd
from sqlalchemy.engine import Engine

from src.database.repositories import query_dataframe


def get_basket_negative_margin_diagnostics(engine: Engine) -> pd.DataFrame:
    """Identify night orders with negative variable contribution by fee & promo combination."""
    return query_dataframe(
        engine,
        """
        SELECT
            delivery_fee,
            (promo_code IS NOT NULL) AS has_promo,
            COUNT(*) AS orders,
            COUNT(*) FILTER (WHERE variable_contribution < 0) AS negative_var_orders,
            ROUND(COUNT(*) FILTER (WHERE variable_contribution < 0) * 100.0 / COUNT(*), 2) AS negative_var_pct,
            ROUND(AVG(gmv), 2) AS avg_gmv,
            ROUND(AVG(discount), 2) AS avg_discount,
            ROUND(AVG(variable_contribution), 2) AS avg_var_contrib,
            ROUND(SUM(variable_contribution), 2) AS total_var_contrib
        FROM analytics.order_profitability
        WHERE since_launch = TRUE AND is_night = TRUE
        GROUP BY delivery_fee, (promo_code IS NOT NULL)
        ORDER BY delivery_fee, has_promo;
        """,
    )


def get_delay_vs_refund_check(engine: Engine) -> pd.DataFrame:
    """Test whether delayed deliveries drive higher refund exposure (night vs day)."""
    return query_dataframe(
        engine,
        """
        SELECT
            day_part,
            is_on_time,
            COUNT(*) AS orders,
            COUNT(*) FILTER (WHERE is_refunded) AS refunded_orders,
            ROUND(COUNT(*) FILTER (WHERE is_refunded) * 100.0 / COUNT(*), 2) AS refund_order_pct,
            ROUND(SUM(refund_amount) * 100.0 / SUM(gmv), 2) AS refund_gmv_pct
        FROM analytics.order_profitability
        WHERE since_launch = TRUE
        GROUP BY day_part, is_on_time
        ORDER BY day_part DESC, is_on_time DESC;
        """,
    )


def get_weekly_night_trajectory(engine: Engine) -> pd.DataFrame:
    """Weekly night vs day orders, GMV, and variable contribution (Weeks 9-16)."""
    return query_dataframe(
        engine,
        """
        SELECT
            week_number,
            MIN(order_date_ist) AS week_start_date,
            COUNT(*) FILTER (WHERE is_night) AS night_orders,
            COUNT(*) FILTER (WHERE NOT is_night) AS day_orders,
            ROUND(COUNT(*) FILTER (WHERE is_night) * 100.0 / COUNT(*), 2) AS night_share_pct,
            ROUND(SUM(gmv) FILTER (WHERE is_night), 2) AS night_gmv,
            ROUND(SUM(variable_contribution) FILTER (WHERE is_night), 2) AS night_var_contrib,
            ROUND(SUM(total_contribution) FILTER (WHERE is_night), 2) AS night_total_contrib
        FROM analytics.order_profitability
        WHERE since_launch = TRUE
        GROUP BY week_number
        ORDER BY week_number;
        """,
    )


def get_city_experiment_breakdown(engine: Engine) -> pd.DataFrame:
    """Cross-tabulate city × experiment_group unit economics for night orders."""
    return query_dataframe(
        engine,
        """
        SELECT
            op.city_clean AS city,
            cm.experiment_group,
            COUNT(*) AS night_orders,
            ROUND(AVG(op.gmv), 2) AS avg_gmv,
            ROUND(AVG(op.delivery_fee), 2) AS avg_delivery_fee,
            ROUND(AVG(op.variable_contribution), 2) AS avg_var_contrib,
            ROUND(SUM(op.variable_contribution), 2) AS total_var_contrib
        FROM analytics.order_profitability op
        JOIN analytics.customer_metrics cm ON op.customer_id = cm.customer_id
        WHERE op.since_launch = TRUE AND op.is_night = TRUE
        GROUP BY op.city_clean, cm.experiment_group
        ORDER BY op.city_clean, cm.experiment_group DESC;
        """,
    )
