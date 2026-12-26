"""Experiment ITT evaluation, Welch/bootstrap inference, MDE sensitivity, and incremental P&L."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats
from sqlalchemy.engine import Engine

from src.database.repositories import query_dataframe


def _two_sample_welch_and_bootstrap(
    x1: np.ndarray,
    x2: np.ndarray,
    n_boot: int = 2000,
    seed: int = 42,
) -> dict[str, Any]:
    """Compute Welch t-test, exact t* 95% CI, bootstrap percentile 95% CI, and 80%-power MDE."""
    n1, n2 = len(x1), len(x2)
    m1, m2 = float(np.mean(x1)), float(np.mean(x2))
    v1, v2 = float(np.var(x1, ddof=1)), float(np.var(x2, ddof=1))
    diff = m1 - m2
    se = float(np.sqrt(v1 / n1 + v2 / n2))

    if se > 0:
        t_stat, p_val = stats.ttest_ind(x1, x2, equal_var=False)
        num = (v1 / n1 + v2 / n2) ** 2
        den = ((v1 / n1) ** 2) / (n1 - 1) + ((v2 / n2) ** 2) / (n2 - 1)
        df_w = float(num / den)
        t_crit = float(stats.t.ppf(0.975, df_w))
        ci_welch = (float(diff - t_crit * se), float(diff + t_crit * se))
    else:
        t_stat, p_val, df_w = 0.0, 1.0, float(n1 + n2 - 2)
        ci_welch = (diff, diff)

    rng = np.random.default_rng(seed)
    boot_diffs = np.empty(n_boot, dtype=float)
    chunk = 250
    for start in range(0, n_boot, chunk):
        k = min(chunk, n_boot - start)
        idx1 = rng.integers(0, n1, size=(k, n1))
        idx2 = rng.integers(0, n2, size=(k, n2))
        boot_diffs[start : start + k] = x1[idx1].mean(axis=1) - x2[idx2].mean(axis=1)
    ci_boot = (
        float(np.quantile(boot_diffs, 0.025)),
        float(np.quantile(boot_diffs, 0.975)),
    )

    z_alpha = float(stats.norm.ppf(0.975))
    z_beta = float(stats.norm.ppf(0.80))
    mde_80 = float((z_alpha + z_beta) * se)
    mde_80_pct = float(mde_80 / abs(m2) * 100.0) if m2 != 0 else 0.0

    return {
        "free_mean": m1,
        "ctrl_mean": m2,
        "free_sd": float(np.sqrt(v1)),
        "ctrl_sd": float(np.sqrt(v2)),
        "diff": diff,
        "se": se,
        "df": df_w,
        "t_stat": float(t_stat),
        "p_value": float(p_val),
        "ci95": ci_welch,
        "boot_ci95": ci_boot,
        "mde_80": mde_80,
        "mde_80_pct": mde_80_pct,
    }


def compute_experiment_statistics_from_df(
    cust_df: pd.DataFrame,
    n_boot: int = 2000,
    seed: int = 42,
) -> dict[str, Any]:
    """Run all customer-level ITT inference checks from a per-assigned-user DataFrame."""
    free = cust_df[cust_df["experiment_group"] == "free_delivery"]
    ctrl = cust_df[cust_df["experiment_group"] == "control"]
    n1, n2 = len(free), len(ctrl)
    if n1 == 0 or n2 == 0:
        raise ValueError("Both 'free_delivery' and 'control' groups must contain assigned users.")

    night_ord = _two_sample_welch_and_bootstrap(
        free["night_orders_since_launch"].to_numpy(dtype=float),
        ctrl["night_orders_since_launch"].to_numpy(dtype=float),
        n_boot=n_boot,
        seed=seed,
    )
    var_contrib = _two_sample_welch_and_bootstrap(
        free["night_variable_contribution"].to_numpy(dtype=float),
        ctrl["night_variable_contribution"].to_numpy(dtype=float),
        n_boot=n_boot,
        seed=seed + 1,
    )
    day_ord = _two_sample_welch_and_bootstrap(
        free["day_orders_since_launch"].to_numpy(dtype=float),
        ctrl["day_orders_since_launch"].to_numpy(dtype=float),
        n_boot=n_boot,
        seed=seed + 2,
    )
    conv_stat = _two_sample_welch_and_bootstrap(
        free["is_night_active"].to_numpy(dtype=float),
        ctrl["is_night_active"].to_numpy(dtype=float),
        n_boot=n_boot,
        seed=seed + 3,
    )

    # Pooled two-proportion z-test on night conversion rate
    p1 = conv_stat["free_mean"]
    p2 = conv_stat["ctrl_mean"]
    p_pool = float(free["is_night_active"].sum() + ctrl["is_night_active"].sum()) / (n1 + n2)
    se_pool = float(np.sqrt(p_pool * (1.0 - p_pool) * (1.0 / n1 + 1.0 / n2)))
    z_conv = (p1 - p2) / se_pool if se_pool > 0 else 0.0
    p_conv = float(2.0 * (1.0 - stats.norm.cdf(abs(z_conv))))

    # Post-hoc illustrative TOST & power sensitivity for day cannibalization
    # Note: No equivalence margin was pre-registered; shown strictly as exploratory sensitivity.
    z_alpha = float(stats.norm.ppf(0.975))
    cannibal_sensitivity: list[dict[str, float]] = []
    if day_ord["se"] > 0:
        for margin in (0.05, 0.10, 0.15):
            t_low = (day_ord["diff"] - (-margin)) / day_ord["se"]
            t_high = (day_ord["diff"] - margin) / day_ord["se"]
            p_low = float(1.0 - stats.t.cdf(t_low, day_ord["df"]))
            p_high = float(stats.t.cdf(t_high, day_ord["df"]))
            ncp = margin / day_ord["se"]
            power_detect = float(
                1.0 - stats.norm.cdf(z_alpha - ncp) + stats.norm.cdf(-z_alpha - ncp)
            )
            cannibal_sensitivity.append(
                {
                    "margin_orders_per_user": margin,
                    "margin_pct_of_ctrl": margin / day_ord["ctrl_mean"] * 100.0
                    if day_ord["ctrl_mean"]
                    else 0.0,
                    "tost_p_value": max(p_low, p_high),
                    "detection_power_pct": power_detect * 100.0,
                }
            )

    return {
        "n_free": n1,
        "n_control": n2,
        "n_boot": n_boot,
        "bootstrap_seed": seed,
        # Night orders / assigned user
        "orders_per_user_free_mean": night_ord["free_mean"],
        "orders_per_user_ctrl_mean": night_ord["ctrl_mean"],
        "orders_per_user_diff": night_ord["diff"],
        "orders_per_user_se": night_ord["se"],
        "orders_per_user_df": night_ord["df"],
        "orders_per_user_ci95": night_ord["ci95"],
        "orders_per_user_boot_ci95": night_ord["boot_ci95"],
        "orders_per_user_t": night_ord["t_stat"],
        "orders_per_user_p": night_ord["p_value"],
        "orders_per_user_mde_80": night_ord["mde_80"],
        "orders_per_user_mde_80_pct": night_ord["mde_80_pct"],
        # Night conversion rate
        "conversion_free_pct": p1 * 100.0,
        "conversion_ctrl_pct": p2 * 100.0,
        "conversion_diff_pp": (p1 - p2) * 100.0,
        "conversion_ci95_pp": (conv_stat["ci95"][0] * 100.0, conv_stat["ci95"][1] * 100.0),
        "conversion_boot_ci95_pp": (
            conv_stat["boot_ci95"][0] * 100.0,
            conv_stat["boot_ci95"][1] * 100.0,
        ),
        "conversion_z": float(z_conv),
        "conversion_p": p_conv,
        "conversion_mde_80_pp": conv_stat["mde_80"] * 100.0,
        # Variable contribution / assigned user
        "var_contrib_free_mean": var_contrib["free_mean"],
        "var_contrib_ctrl_mean": var_contrib["ctrl_mean"],
        "var_contrib_per_user_diff": var_contrib["diff"],
        "var_contrib_per_user_se": var_contrib["se"],
        "var_contrib_per_user_df": var_contrib["df"],
        "var_contrib_per_user_ci95": var_contrib["ci95"],
        "var_contrib_per_user_boot_ci95": var_contrib["boot_ci95"],
        "var_contrib_per_user_t": var_contrib["t_stat"],
        "var_contrib_per_user_p": var_contrib["p_value"],
        "var_contrib_mde_80": var_contrib["mde_80"],
        # Day-order cannibalization audit
        "day_orders_free_mean": day_ord["free_mean"],
        "day_orders_ctrl_mean": day_ord["ctrl_mean"],
        "day_orders_diff": day_ord["diff"],
        "day_orders_se": day_ord["se"],
        "day_orders_df": day_ord["df"],
        "day_orders_ci95": day_ord["ci95"],
        "day_orders_boot_ci95": day_ord["boot_ci95"],
        "day_orders_t": day_ord["t_stat"],
        "day_orders_p": day_ord["p_value"],
        "day_orders_mde_80": day_ord["mde_80"],
        "day_orders_mde_80_pct": day_ord["mde_80_pct"],
        "cannibalization_sensitivity": cannibal_sensitivity,
    }


def get_experiment_order_unit_economics(engine: Engine) -> pd.DataFrame:
    """Fetch aggregate order-level Night unit economics split by randomized experiment arm."""
    return query_dataframe(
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


def run_experiment_statistical_analysis(engine: Engine) -> dict[str, Any]:
    """Compute ITT metrics, Welch & bootstrap 95% CIs, MDE sensitivity, and incremental P&L."""
    with ThreadPoolExecutor(max_workers=3) as pool:
        f_itt = pool.submit(
            query_dataframe,
            engine,
            "SELECT * FROM reporting.v_experiment_itt ORDER BY experiment_group DESC;",
        )
        f_cust = pool.submit(
            query_dataframe,
            engine,
            """
            SELECT
                experiment_group,
                night_orders_since_launch,
                day_orders_since_launch,
                night_variable_contribution,
                is_night_active
            FROM analytics.customer_metrics;
            """,
        )
        f_unit = pool.submit(get_experiment_order_unit_economics, engine)
        itt_df = f_itt.result()
        cust_df = f_cust.result()
        order_unit_econ = f_unit.result()

    tests = compute_experiment_statistics_from_df(cust_df)

    return {
        "itt_summary": itt_df,
        "order_unit_economics": order_unit_econ,
        "tests": tests,
    }
