"""Timestamp parsing and UTC-to-IST conversion using source-system rules."""

from __future__ import annotations

from pyspark.sql import DataFrame
from pyspark.sql import functions as F
from pyspark.sql.types import TimestampNTZType

from src.utils.constants import (
    IST_TIMEZONE,
    SOURCE_SYSTEM_APP,
    SOURCE_SYSTEM_LEGACY_POS,
)


def convert_timestamps_to_ist(df: DataFrame) -> DataFrame:
    """Parse raw timestamps and convert UTC timestamps into wall-clock IST.

    Rules verified against raw data:
    - source_system == 'legacy_pos' (or ISO-8601 strings ending in 'Z' / offset):
      Parsed as UTC instant and converted to Asia/Kolkata (+05:30).
    - source_system == 'app' (naive 'YYYY-MM-DD HH:MM:SS' or ISO without offset):
      Interpreted directly in Asia/Kolkata IST.

    Preserves `created_at_raw` and sets `is_utc_source` based on source metadata/format,
    never inferred from converted values.
    """
    raw_col = F.trim(F.col("created_at"))
    has_tz_suffix = raw_col.rlike(r"(Z|[+-]\d{2}:?\d{2})$")
    is_utc_source = (F.col("source_system") == F.lit(SOURCE_SYSTEM_LEGACY_POS)) | raw_col.endswith("Z")

    # Timezone-aware ISO-8601 (e.g. 2026-08-24T13:17:47Z or +00:00)
    parsed_iso_tz = F.coalesce(
        F.try_to_timestamp(raw_col, F.lit("yyyy-MM-dd'T'HH:mm:ssX")),
        F.try_to_timestamp(raw_col, F.lit("yyyy-MM-dd'T'HH:mm:ss.SSSX")),
        F.try_to_timestamp(raw_col, F.lit("yyyy-MM-dd HH:mm:ssX")),
    )

    # Naive strings without timezone suffix
    parsed_naive_ntz = F.coalesce(
        F.try_to_timestamp(raw_col, F.lit("yyyy-MM-dd HH:mm:ss")).cast(TimestampNTZType()),
        F.try_to_timestamp(raw_col, F.lit("yyyy-MM-dd'T'HH:mm:ss")).cast(TimestampNTZType()),
    )

    # Convert UTC naive strings via from_utc_timestamp (requires TimestampType in session TZ)
    parsed_naive_utc_to_ist = F.from_utc_timestamp(
        parsed_naive_ntz.cast("timestamp"),
        F.lit(IST_TIMEZONE),
    ).cast(TimestampNTZType())

    # For timezone-aware strings, Spark parses into instant and casting to TimestampNTZType
    # in session timezone Asia/Kolkata yields wall-clock IST.
    parsed_iso_ist_ntz = F.from_utc_timestamp(
        F.to_utc_timestamp(parsed_iso_tz, F.lit(IST_TIMEZONE)),
        F.lit(IST_TIMEZONE),
    ).cast(TimestampNTZType())

    created_at_ist_ntz = (
        F.when(has_tz_suffix, parsed_iso_ist_ntz)
        .when(F.col("source_system") == F.lit(SOURCE_SYSTEM_LEGACY_POS), parsed_naive_utc_to_ist)
        .when(F.col("source_system") == F.lit(SOURCE_SYSTEM_APP), parsed_naive_ntz)
        .otherwise(F.lit(None).cast(TimestampNTZType()))
    )

    # Also compute UTC TimestampType instant for auditing/cross-checks
    created_at_utc_ts = F.to_utc_timestamp(
        created_at_ist_ntz.cast("timestamp"),
        F.lit(IST_TIMEZONE),
    )

    return (
        df.withColumn("created_at_raw", F.col("created_at"))
        .withColumn("is_utc_source", is_utc_source)
        .withColumn("created_at_ist", created_at_ist_ntz)
        .withColumn("created_at_utc", created_at_utc_ts)
    )
