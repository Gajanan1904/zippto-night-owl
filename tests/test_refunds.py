"""Tests for refund linkage and original timestamp/city attribution."""

from __future__ import annotations

from src.cleaning.city_standardizer import standardize_city
from src.cleaning.refund_handler import extract_and_link_refunds
from src.cleaning.timestamp_handler import convert_timestamps_to_ist
from src.ingestion.load_orders import RAW_ORDERS_SCHEMA


def test_refund_links_to_original_order_timestamp_and_catches_orphans(spark):
    rows = [
        # Original order at Night since launch (01:30 IST on 2026-10-05)
        ("O100", "C1", "S1", "R1", "Bengaluru", "2026-10-05 01:30:00", "app", "DELIVERED", 600.0, 0.0, 25.0, None, 15, 11.0, False),
        # Refund occurs during Day (14:00 IST on 2026-10-05) -> MUST attribute to Night!
        ("O100-R", "C1", "S1", "R1", "Bengaluru", "2026-10-05 14:00:00", "app", "REFUNDED", -300.0, 0.0, 0.0, None, 15, None, False),
        # Original order pre-launch (2026-09-27 23:00 IST)
        ("O101", "C2", "S2", "R2", "Mumbai", "2026-09-27 23:00:00", "app", "DELIVERED", 400.0, 0.0, 15.0, None, 10, 9.0, False),
        # Refund occurs post-launch (2026-09-28 09:00 IST) -> MUST attribute to pre-launch!
        ("O101-R", "C2", "S2", "R2", "Mumbai", "2026-09-28 09:00:00", "app", "REFUNDED", -400.0, 0.0, 0.0, None, 10, None, False),
        # Orphan refund without parent order
        ("O999-R", "C3", "S3", "R3", "Mumbai", "2026-10-05 12:00:00", "app", "REFUNDED", -150.0, 0.0, 0.0, None, 10, None, False),
    ]
    df = convert_timestamps_to_ist(standardize_city(spark.createDataFrame(rows, schema=RAW_ORDERS_SCHEMA)))
    clean_orders, refunds, orphans = extract_and_link_refunds(df)

    assert clean_orders.count() == 2
    assert refunds.count() == 2
    assert orphans.count() == 1
    assert orphans.collect()[0]["record_id"] == "O999-R"

    ref_map = {r["refund_order_id"]: r for r in refunds.collect()}
    assert ref_map["O100-R"]["original_is_night"] is True
    assert ref_map["O100-R"]["original_since_launch"] is True
    assert ref_map["O100-R"]["is_full_refund"] is False

    assert ref_map["O101-R"]["original_since_launch"] is False
    assert ref_map["O101-R"]["original_is_night"] is False
    assert ref_map["O101-R"]["is_full_refund"] is True
