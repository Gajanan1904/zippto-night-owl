"""Tests for Intention-to-Treat experiment denominator and lift math."""

from __future__ import annotations

from datetime import date

import pytest

from src.transformations.customer_metrics import build_customer_metrics
from src.transformations.experiment_metrics import build_experiment_results


def test_itt_keeps_zero_order_customers_in_denominator(spark):
    customers = spark.createDataFrame(
        [
            ("C1", "Bengaluru", date(2026, 5, 1)),
            ("C2", "Bengaluru", date(2026, 5, 1)),
            ("C3", "Mumbai", date(2026, 5, 1)),
            ("C4", "Mumbai", date(2026, 5, 1)),
        ],
        ["customer_id", "city", "signup_date"],
    )
    experiments = spark.createDataFrame(
        [
            ("C1", "free_delivery", date(2026, 9, 28)),
            ("C2", "free_delivery", date(2026, 9, 28)),
            ("C3", "control", date(2026, 9, 28)),
            ("C4", "control", date(2026, 9, 28)),
        ],
        ["customer_id", "experiment_group", "assigned_at"],
    )
    # C1 placed 3 night orders; C2 placed 0; C3 placed 2 night orders; C4 placed 0 (only day order)
    orders_prof = spark.createDataFrame(
        [
            ("O1", "C1", True, True, 400.0, 50.0, 20.0),
            ("O2", "C1", True, True, 500.0, 60.0, 30.0),
            ("O3", "C1", True, True, 600.0, 70.0, 40.0),
            ("O4", "C3", True, True, 450.0, 80.0, 50.0),
            ("O5", "C3", True, True, 550.0, 90.0, 60.0),
            ("O6", "C4", True, False, 500.0, 100.0, 100.0),
        ],
        [
            "order_id",
            "customer_id",
            "since_launch",
            "is_night",
            "gmv",
            "variable_contribution",
            "total_contribution",
        ],
    )

    cm = build_customer_metrics(customers, experiments, orders_prof)
    exp = build_experiment_results(cm)
    by_grp = {r["experiment_group"]: r for r in exp.collect()}

    assert by_grp["free_delivery"]["assigned_users"] == 2
    assert by_grp["free_delivery"]["night_orders"] == 3
    assert by_grp["free_delivery"]["night_orders_per_assigned_user"] == pytest.approx(1.5, abs=1e-6)

    assert by_grp["control"]["assigned_users"] == 2
    assert by_grp["control"]["night_orders"] == 2
    assert by_grp["control"]["night_orders_per_assigned_user"] == pytest.approx(1.0, abs=1e-6)

    lift_pct = (
        (by_grp["free_delivery"]["night_orders_per_assigned_user"]
         - by_grp["control"]["night_orders_per_assigned_user"])
        / by_grp["control"]["night_orders_per_assigned_user"]
        * 100.0
    )
    assert lift_pct == pytest.approx(50.0, abs=1e-4)
