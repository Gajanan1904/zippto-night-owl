"""Integration, simulator math, and cross-engine reproducibility tests."""

from __future__ import annotations

import pandas as pd
import pytest

from config.settings import get_settings
from src.analytics.mandatory_questions import compute_mandatory_questions_from_db
from src.database.connection import get_engine, test_connection as check_db_connection
from src.database.repositories import query_dataframe
from streamlit_app.services.simulator_service import (
    BaselineNightParameters,
    ScenarioAssumptions,
    simulate_scenario,
)


def test_scenario_simulator_math_and_breakeven():
    baseline = BaselineNightParameters(
        scope_label="TestCity",
        nights_count=10,
        active_stores=2,
        orders=600,
        aov=500.0,
        avg_discount=10.0,
        avg_delivery_fee=0.0,
        gross_margin_rate=0.22,
        rider_cost_per_order=58.0,
        packaging_cost_per_order=7.0,
        night_store_cost_per_night=2300.0,
        refund_rate_pct=2.5,
    )
    # Net rev/order = 0.22*(500-10) + 0 = 107.8; var contrib/order = 107.8 - 65 = 42.8
    # Total fixed = 2 * 10 * 2300 = 46,000; total contrib = 600 * 42.8 - 46000 = 25680 - 46000 = -20320
    assert baseline.variable_contribution_per_order == pytest.approx(42.8, abs=1e-4)
    assert baseline.total_contribution == pytest.approx(-20320.0, abs=1e-2)

    assumptions = ScenarioAssumptions(
        delivery_fee=25.0,
        discount_amount=10.0,
        rider_cost_per_order=58.0,
        packaging_cost_per_order=7.0,
        night_store_cost_per_night=2300.0,
        active_stores=1,
        order_volume=600,
        aov=500.0,
        nights_count=10,
    )
    sim = simulate_scenario(baseline, assumptions)
    # Simulated var contrib/order = 42.8 + 25 = 67.8; fixed = 23,000; total = 40680 - 23000 = +17680
    assert sim.simulated.variable_contribution_per_order == pytest.approx(67.8, abs=1e-4)
    assert sim.simulated.total_contribution == pytest.approx(17680.0, abs=1e-2)
    assert sim.delta_contribution == pytest.approx(38000.0, abs=1e-2)


def test_postgres_and_gold_parquet_reconciliation():
    """Verify PostgreSQL reporting views reconcile with Spark Gold Parquet tables."""
    settings = get_settings()
    if not settings.db.is_configured or not check_db_connection(settings.db):
        pytest.skip("PostgreSQL not configured or reachable in this test environment")

    gold_op = settings.gold_data_dir / "order_profitability"
    if not gold_op.exists():
        pytest.skip("Gold Parquet datasets not yet generated")

    engine = get_engine(settings.db)
    try:
        mq_list = compute_mandatory_questions_from_db(
            engine,
            gold_dir=settings.gold_data_dir,
            processed_dir=settings.processed_data_dir,
        )
        assert len(mq_list) == 12
        assert all(m.spark_reconciled for m in mq_list)

        # Cross-check Q6 night total contribution between PostgreSQL reporting view and Gold Parquet
        pg_night = query_dataframe(
            engine,
            "SELECT delivered_orders, total_contribution, night_store_fixed_cost FROM reporting.v_executive_kpis WHERE day_part = 'Night';",
        ).iloc[0]
        pq_op = pd.read_parquet(gold_op)
        pq_sn = pd.read_parquet(settings.gold_data_dir / "store_night_economics")
        pq_night_var = float(pq_op[(pq_op["since_launch"]) & (pq_op["is_night"])]["variable_contribution"].sum())
        pq_night_fixed = float(pq_sn["night_store_fixed_cost"].sum())

        assert int(pg_night["delivered_orders"]) == int(len(pq_op[(pq_op["since_launch"]) & (pq_op["is_night"])]))
        assert float(pg_night["night_store_fixed_cost"]) == pytest.approx(pq_night_fixed, abs=1.0)
        assert float(pg_night["total_contribution"]) == pytest.approx(pq_night_var - pq_night_fixed, abs=5.0)
    finally:
        engine.dispose()
