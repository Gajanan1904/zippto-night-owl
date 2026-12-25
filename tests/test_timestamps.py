"""Tests for UTC/IST conversion, midnight/4AM boundaries, and invalid timestamps."""

from __future__ import annotations

from datetime import datetime

from src.cleaning.timestamp_handler import convert_timestamps_to_ist
from src.ingestion.load_orders import RAW_ORDERS_SCHEMA
from src.transformations.order_features import enrich_order_features


def test_utc_to_ist_and_midnight_boundaries(spark):
    rows = [
        # 18:30:00 UTC on Oct 24 -> 00:00:00 IST on Oct 25 (Date change + exact 00:00 Night boundary)
        ("O1", "C1", "S1", "R1", "Bengaluru", "2026-10-24T18:30:00Z", "legacy_pos", "DELIVERED", 500.0, 0.0, 25.0, None, 15, 12.0, False),
        # 22:29:59 UTC on Oct 24 -> 03:59:59 IST on Oct 25 (Still Night)
        ("O2", "C1", "S1", "R1", "Bengaluru", "2026-10-24T22:29:59Z", "legacy_pos", "DELIVERED", 500.0, 0.0, 25.0, None, 15, 12.0, False),
        # Exact 04:00:00 IST on app -> Day (04:00 exclusive)
        ("O3", "C1", "S1", "R1", "Bengaluru", "2026-10-25 04:00:00", "app", "DELIVERED", 500.0, 0.0, 15.0, None, 10, 9.0, False),
        # Exact 00:00:00 IST on app on launch day -> Night & since_launch=True
        ("O4", "C1", "S1", "R1", "Bengaluru", "2026-09-28 00:00:00", "app", "DELIVERED", 500.0, 0.0, 25.0, None, 15, 10.0, False),
        # 2026-09-27 18:29:59Z -> 2026-09-27 23:59:59 IST -> pre-launch & Day
        ("O5", "C1", "S1", "R1", "Bengaluru", "2026-09-27T18:29:59Z", "legacy_pos", "DELIVERED", 500.0, 0.0, 15.0, None, 10, 8.0, False),
        # Malformed timestamp -> must return NULL without throwing
        ("O6", "C1", "S1", "R1", "Bengaluru", "NOT-A-DATE", "app", "DELIVERED", 500.0, 0.0, 15.0, None, 10, 8.0, False),
    ]
    df = spark.createDataFrame(rows, schema=RAW_ORDERS_SCHEMA)
    df = df.withColumn("city_clean", df["city"])
    ts_df = convert_timestamps_to_ist(df)
    feat_df = enrich_order_features(ts_df).collect()
    by_id = {r["order_id"]: r for r in feat_df}

    # O1: UTC->IST shifted date to 2026-10-25 00:00:00, Night, is_utc_source=True
    assert by_id["O1"]["created_at_ist"] == datetime(2026, 10, 25, 0, 0, 0)
    assert by_id["O1"]["is_night"] is True
    assert by_id["O1"]["is_utc_source"] is True
    assert by_id["O1"]["since_launch"] is True

    # O2: 03:59:59 IST -> Night
    assert by_id["O2"]["created_at_ist"] == datetime(2026, 10, 25, 3, 59, 59)
    assert by_id["O2"]["is_night"] is True

    # O3: 04:00:00 IST -> Day, app -> is_utc_source=False
    assert by_id["O3"]["created_at_ist"] == datetime(2026, 10, 25, 4, 0, 0)
    assert by_id["O3"]["is_night"] is False
    assert by_id["O3"]["is_utc_source"] is False

    # O4: Launch boundary exact 2026-09-28 00:00:00 -> Night & since_launch
    assert by_id["O4"]["since_launch"] is True
    assert by_id["O4"]["is_night"] is True

    # O5: 1 second before launch in IST
    assert by_id["O5"]["created_at_ist"] == datetime(2026, 9, 27, 23, 59, 59)
    assert by_id["O5"]["since_launch"] is False
    assert by_id["O5"]["is_night"] is False

    # O6: Invalid timestamp safely null
    assert by_id["O6"]["created_at_ist"] is None
