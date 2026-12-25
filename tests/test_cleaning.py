"""Tests for city standardization and transaction-level deduplication."""

from __future__ import annotations

from pyspark.sql import functions as F

from src.cleaning.city_standardizer import standardize_city
from src.cleaning.duplicate_handler import deduplicate_orders
from src.cleaning.timestamp_handler import convert_timestamps_to_ist


def test_city_standardization(spark):
    rows = [
        ("1", "bengaluru "),
        ("2", "Bangalore"),
        ("3", "BLR"),
        ("4", "Bombay"),
        ("5", "mumbai"),
        ("6", "Gurgaon"),
        ("7", "Hyd"),
        ("8", "hyderabad "),
        ("9", "UnknownCity"),
    ]
    df = standardize_city(spark.createDataFrame(rows, ["id", "city"]))
    out = {r["id"]: r["city_clean"] for r in df.collect()}
    assert out["1"] == "Bengaluru"
    assert out["2"] == "Bengaluru"
    assert out["3"] == "Bengaluru"
    assert out["4"] == "Mumbai"
    assert out["5"] == "Mumbai"
    assert out["6"] == "Gurugram"
    assert out["7"] == "Hyderabad"
    assert out["8"] == "Hyderabad"
    assert out["9"] is None


def test_deduplication_identical_and_cross_system(spark):
    rows = [
        # Identical duplicate pair (O1)
        ("O1", "C1", "S1", "R1", "Mumbai", "2026-10-01 10:00:00", "app", "DELIVERED", 400.0, 0.0, 15.0, None, 10, 8.0, False, 1),
        ("O1", "C1", "S1", "R1", "Mumbai", "2026-10-01 10:00:00", "app", "DELIVERED", 400.0, 0.0, 15.0, None, 10, 8.0, False, 2),
        # Cross-system duplicate with UTC/IST + city spelling difference (same business transaction, O2)
        ("O2", "C2", "S2", "R2", "Bombay", "2026-10-01T04:30:00Z", "legacy_pos", "DELIVERED", 500.0, 50.0, 15.0, "SAVE15", 10, 9.0, False, 3),
        ("O2", "C2", "S2", "R2", "mumbai ", "2026-10-01 10:00:00", "app", "DELIVERED", 500.0, 50.0, 15.0, "SAVE15", 10, 9.0, False, 4),
        # True conflicting duplicate (different GMV, O3)
        ("O3", "C3", "S3", "R3", "Bengaluru", "2026-10-01 11:00:00", "app", "DELIVERED", 300.0, 0.0, 15.0, None, 10, 7.0, False, 5),
        ("O3", "C3", "S3", "R3", "Bengaluru", "2026-10-01 11:00:00", "app", "DELIVERED", 350.0, 0.0, 15.0, None, 10, 7.0, False, 6),
    ]
    cols = [
        "order_id", "customer_id", "store_id", "rider_id", "city", "created_at",
        "source_system", "status", "gmv", "discount", "delivery_fee", "promo_code",
        "promised_minutes", "delivered_minutes", "is_test", "raw_row_seq",
    ]
    df = convert_timestamps_to_ist(standardize_city(spark.createDataFrame(rows, schema=cols)))
    dedup_df, conflicts_df, stats = deduplicate_orders(df)

    assert stats.raw_row_count == 6
    assert stats.unique_order_id_count == 3
    assert stats.total_duplicates_removed == 3
    assert stats.exact_row_duplicates_removed == 1
    assert stats.raw_conflicting_duplicates_removed == 2
    assert stats.post_norm_business_conflicts == 1
    assert dedup_df.count() == 3
    assert conflicts_df.filter(F.col("record_id") == "O3").count() == 2
    # O2 should retain `app` row by deterministic rule
    o2 = dedup_df.filter(F.col("order_id") == "O2").collect()[0]
    assert o2["source_system"] == "app"
    assert o2["city_clean"] == "Mumbai"
