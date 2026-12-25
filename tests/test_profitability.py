"""Hand-calculated synthetic financial tests for cost_sheet.json and zero-order store-nights."""

from __future__ import annotations

import pytest

from src.cleaning.city_standardizer import standardize_city
from src.cleaning.refund_handler import extract_and_link_refunds
from src.cleaning.timestamp_handler import convert_timestamps_to_ist
from src.transformations.order_features import enrich_order_features
from src.transformations.profitability import (
    build_order_profitability,
    build_store_night_economics,
)


def test_profitability_formula_and_zero_order_store_nights(spark, monkeypatch):
    # Restrict calendar range to 2 launch nights for deterministic hand verification
    monkeypatch.setattr("src.transformations.profitability.LAUNCH_DATE_STR", "2026-09-28")
    monkeypatch.setattr("src.transformations.profitability.DATASET_END_DATE_STR", "2026-09-29")

    cost_sheet = {
        "gross_margin_on_goods": 0.22,
        "packaging_cost_per_order": 7.0,
        "night_store_cost_per_store_per_night_inr": 2300.0,
    }
    rider_costs = spark.createDataFrame([(1, 58.0), (12, 34.0)], ["hour", "rider_cost_per_order"])
    stores = spark.createDataFrame(
        [("SBEN00", "Bengaluru", True), ("SBEN04", "Bengaluru", False)],
        ["store_id", "city", "night_enabled"],
    )

    # Orders:
    # - ON1 (Night 2026-09-28 01:00): GMV=500, discount=50, fee=25 -> NetRev = 0.22*450 + 25 = 124.0; VarContrib = 124 - 58 - 7 = 59.0
    # - OD1 (Day 2026-09-28 12:00): GMV=1000, discount=0, fee=15 -> NetRev = 0.22*1000 + 15 = 235.0; VarContrib = 235 - 34 - 7 = 194.0
    # Note: Night 2026-09-29 has ZERO orders for SBEN00!
    orders_rows = [
        ("ON1", "C1", "SBEN00", "R1", "Bengaluru", "2026-09-28 01:00:00", "app", "DELIVERED", 500.0, 50.0, 25.0, "NIGHT15", 15, 10.0, False),
        ("OD1", "C1", "SBEN04", "R1", "Bengaluru", "2026-09-28 12:00:00", "app", "DELIVERED", 1000.0, 0.0, 15.0, None, 10, 8.0, False),
    ]
    cols = [
        "order_id", "customer_id", "store_id", "rider_id", "city", "created_at",
        "source_system", "status", "gmv", "discount", "delivery_fee", "promo_code",
        "promised_minutes", "delivered_minutes", "is_test",
    ]
    df = enrich_order_features(
        convert_timestamps_to_ist(standardize_city(spark.createDataFrame(orders_rows, schema=cols)))
    )
    clean_orders, refunds, _ = extract_and_link_refunds(df)

    op = build_order_profitability(clean_orders, refunds, stores, rider_costs, cost_sheet)
    op_map = {r["order_id"]: r for r in op.collect()}

    assert op_map["ON1"]["net_revenue"] == pytest.approx(124.0, abs=1e-4)
    assert op_map["ON1"]["variable_contribution"] == pytest.approx(59.0, abs=1e-4)
    assert op_map["OD1"]["net_revenue"] == pytest.approx(235.0, abs=1e-4)
    assert op_map["OD1"]["variable_contribution"] == pytest.approx(194.0, abs=1e-4)
    assert op_map["OD1"]["allocated_night_store_cost"] == pytest.approx(0.0, abs=1e-4)

    sn = build_store_night_economics(spark, op, stores, cost_sheet)
    sn_rows = {str(r["night_date"]): r for r in sn.collect()}

    # Both 2026-09-28 and zero-order 2026-09-29 must appear with ₹2,300 fixed cost each
    assert len(sn_rows) == 2
    assert sn_rows["2026-09-28"]["night_orders"] == 1
    assert sn_rows["2026-09-28"]["total_contribution"] == pytest.approx(59.0 - 2300.0, abs=1e-2)
    assert sn_rows["2026-09-29"]["night_orders"] == 0
    assert sn_rows["2026-09-29"]["is_zero_order_store_night"] is True
    assert sn_rows["2026-09-29"]["night_store_fixed_cost"] == pytest.approx(2300.0, abs=1e-2)
    assert sn_rows["2026-09-29"]["total_contribution"] == pytest.approx(-2300.0, abs=1e-2)

    # Aggregate night contribution = 59.0 - 4600.0 = -4541.0
    total_night_contrib = sum(r["total_contribution"] for r in sn_rows.values())
    assert total_night_contrib == pytest.approx(-4541.0, abs=1e-2)
