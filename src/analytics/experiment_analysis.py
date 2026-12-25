"""Experiment ITT evaluation, statistical uncertainty tests, and incremental economics."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from scipy import stats
from sqlalchemy.engine import Engine

from src.database.repositories import query_dataframe


def run_experiment_statistical_analysis(engine: Engine) -> dict[str, Any]:
    """Compute ITT metrics, 95% confidence intervals, hypothesis tests, and incremental P&L."""
    itt_df = query_dataframe(
        engine,
        """
        SELECT *
        FROM reporting.v_experiment_itt
        ORDER BY experiment_group DESC;
        """,
    )

    cust_df = query_dataframe(
        engine,
        """
        SELECT
            experiment_group,
            night_orders_since_launch,
            day_orders_since_launch,
            pre_launch_orders,
            night_gmv_since_launch,
            night_variable_contribution,
            is_night_active,
            is_night_repeat
        FROM analytics.customer_metrics;
        """,
    )

    free = cust_df[cust_df["experiment_group"] == "free_delivery"]
    ctrl = cust_df[cust_df["experiment_group"] == "control"]

    # Welch's t-test on night orders per assigned user
    t_ord, p_ord = stats.ttest_ind(
        free["night_orders_since_launch"],
        ctrl["night_orders_since_launch"],
        equal_var=False,
    )
    diff_ord = float(free["night_orders_since_launch"].mean() - ctrl["night_orders_since_launch"].mean())
    se_ord = float(
        np.sqrt(
            free["night_orders_since_launch"].var(ddof=1) / len(free)
            + ctrl["night_orders_since_launch"].var(ddof=1) / len(ctrl)
        )
    )
    ci_ord_low, ci_ord_high = diff_ord - 1.96 * se_ord, diff_ord + 1.96 * se_ord

    # Two-proportion z-test on night conversion rate
    p1 = float(free["is_night_active"].mean())
    p2 = float(ctrl["is_night_active"].mean())
    n1, n2 = len(free), len(ctrl)
    p_pool = (free["is_night_active"].sum() + ctrl["is_night_active"].sum()) / (n1 + n2)
    se_pool = float(np.sqrt(p_pool * (1 - p_pool) * (1 / n1 + 1 / n2)))
    z_conv = (p1 - p2) / se_pool if se_pool > 0 else 0.0
    p_conv = float(2 * (1 - stats.norm.cdf(abs(z_conv))))

    # Welch's t-test on variable contribution per assigned user
    t_vc, p_vc = stats.ttest_ind(
        free["night_variable_contribution"],
        ctrl["night_variable_contribution"],
        equal_var=False,
    )
    diff_vc = float(
        free["night_variable_contribution"].mean() - ctrl["night_variable_contribution"].mean()
    )
    se_vc = float(
        np.sqrt(
            free["night_variable_contribution"].var(ddof=1) / len(free)
            + ctrl["night_variable_contribution"].var(ddof=1) / len(ctrl)
        )
    )

    # Cannibalization check on day orders since launch
    t_day, p_day = stats.ttest_ind(
        free["day_orders_since_launch"],
        ctrl["day_orders_since_launch"],
        equal_var=False,
    )

    order_unit_econ = query_dataframe(
        engine,
        """
        SELECT
            cm.experiment_group,
            COUNT(op.order_id) AS night_orders,
            ROUND(AVG(op.gmv), 2) AS avg_gmv,
            ROUND(AVG(op.discount), 2) AS avg_discount,
            ROUND(AVG(op.delivery_fee), 2) AS avg_delivery_fee,
            ROUND(AVG(op.net_revenue), 2) AS avg_net_revenue,
            ROUND(AVG(op.variable_contribution), 2) AS avg_var_contrib,
            ROUND(SUM(op.variable_contribution), 2) AS total_var_contrib,
            COUNT(*) FILTER (WHERE op.variable_contribution < 0) AS neg_var_orders
        FROM analytics.order_profitability op
        JOIN analytics.customer_metrics cm ON op.customer_id = cm.customer_id
        WHERE op.since_launch = TRUE AND op.is_night = TRUE
        GROUP BY cm.experiment_group
        ORDER BY cm.experiment_group DESC;
        """,
    )

    return {
        "itt_summary": itt_df,
        "order_unit_economics": order_unit_econ,
        "tests": {
            "orders_per_user_diff": diff_ord,
            "orders_per_user_ci95": (ci_ord_low, ci_ord_high),
            "orders_per_user_t": float(t_ord),
            "orders_per_user_p": float(p_ord),
            "conversion_diff_pp": (p1 - p2) * 100.0,
            "conversion_z": float(z_conv),
            "conversion_p": p_conv,
            "var_contrib_per_user_diff": diff_vc,
            "var_contrib_per_user_ci95": (diff_vc - 1.96 * se_vc, diff_vc + 1.96 * se_vc),
            "var_contrib_per_user_t": float(t_vc),
            "var_contrib_per_user_p": float(p_vc),
            "day_orders_diff": float(
                free["day_orders_since_launch"].mean() - ctrl["day_orders_since_launch"].mean()
            ),
            "day_orders_t": float(t_day),
            "day_orders_p": float(p_day),
        },
    }
