"""Tests for error handling and edge cases (missing files, schema drift, orphan FKs, missing durations)."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from src.cleaning.city_standardizer import standardize_city
from src.cleaning.timestamp_handler import convert_timestamps_to_ist
from src.cleaning.validation import validate_orders_and_collect_exceptions
from src.ingestion.load_orders import RAW_ORDERS_SCHEMA, load_raw_orders
from src.transformations.order_features import enrich_order_features
from src.transformations.profitability import build_order_profitability
from src.utils.helpers import validate_raw_files_present


def test_missing_raw_file_raises_clear_error(tmp_path: Path):
    with pytest.raises(FileNotFoundError, match="Missing or empty raw dataset files"):
        validate_raw_files_present(tmp_path, ("orders.csv",))


def test_unexpected_orders_columns_raises_value_error(spark, tmp_path: Path):
    bad_csv = tmp_path / "orders.csv"
    bad_csv.write_text("order_id,wrong_col\nO1,123\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Unexpected columns in orders.csv"):
        load_raw_orders(spark, tmp_path, "batch_test")


def test_validation_catches_orphans_negative_gmv_and_missing_duration(spark):
    customers = spark.createDataFrame([("C1", "Bengaluru", date(2026, 1, 1))], ["customer_id", "city", "signup_date"])
    stores = spark.createDataFrame([("S1", "Bengaluru", True)], ["store_id", "city", "night_enabled"])
    riders = spark.createDataFrame([("R1", "Bengaluru")], ["rider_id", "city"])

    rows = [
        # Valid row
        ("OVALID", "C1", "S1", "R1", "Bengaluru", "2026-10-01 01:00:00", "app", "DELIVERED", 400.0, 0.0, 25.0, None, 15, 10.0, False),
        # Orphan customer
        ("OORPH", "C_MISSING", "S1", "R1", "Bengaluru", "2026-10-01 01:00:00", "app", "DELIVERED", 400.0, 0.0, 25.0, None, 15, 10.0, False),
        # Negative GMV on DELIVERED
        ("ONEG", "C1", "S1", "R1", "Bengaluru", "2026-10-01 01:00:00", "app", "DELIVERED", -50.0, 0.0, 25.0, None, 15, 10.0, False),
        # Missing delivered_minutes on DELIVERED
        ("OMISS", "C1", "S1", "R1", "Bengaluru", "2026-10-01 01:00:00", "app", "DELIVERED", 400.0, 0.0, 25.0, None, 15, None, False),
    ]
    df = convert_timestamps_to_ist(standardize_city(spark.createDataFrame(rows, schema=RAW_ORDERS_SCHEMA)))
    valid_df, ex_df = validate_orders_and_collect_exceptions(
        spark, "batch_edge", df, customers, stores, riders
    )

    assert [r["order_id"] for r in valid_df.collect()] == ["OVALID"]
    ex_types = {r["record_id"]: r["exception_type"] for r in ex_df.collect()}
    assert ex_types["OORPH"] == "ORPHAN_CUSTOMER_FK"
    assert ex_types["ONEG"] == "INVALID_FINANCIAL_VALUE"
    assert ex_types["OMISS"] == "MISSING_DELIVERY_DURATION"


def test_missing_hourly_rider_cost_raises_value_error(spark):
    stores = spark.createDataFrame([("S1", "Bengaluru", True)], ["store_id", "city", "night_enabled"])
    # Provide only hour 0, missing hour 1
    rider_costs = spark.createDataFrame([(0, 58.0)], ["hour", "rider_cost_per_order"])
    refunds = spark.createDataFrame(
        [],
        "refund_order_id string, original_order_id string, refund_amount double, is_full_refund boolean",
    )
    rows = [
        ("O1", "C1", "S1", "R1", "Bengaluru", "2026-10-01 01:00:00", "app", "DELIVERED", 400.0, 0.0, 25.0, None, 15, 10.0, False),
    ]
    df = enrich_order_features(
        convert_timestamps_to_ist(standardize_city(spark.createDataFrame(rows, schema=RAW_ORDERS_SCHEMA)))
    )
    with pytest.raises(ValueError, match="missing hourly rider cost"):
        build_order_profitability(
            df,
            refunds,
            stores,
            rider_costs,
            {"gross_margin_on_goods": 0.22, "packaging_cost_per_order": 7.0, "night_store_cost_per_store_per_night_inr": 2300.0},
        )
