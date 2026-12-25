"""Order feature engineering for IST hour, night/day classification, launch flag, and SLA."""

from __future__ import annotations

from pyspark.sql import DataFrame
from pyspark.sql import functions as F

from src.utils.constants import (
    DATASET_START_DATE_STR,
    LAUNCH_TIMESTAMP_IST,
    NIGHT_END_HOUR,
    NIGHT_START_HOUR,
    STATUS_DELIVERED,
)


def enrich_order_features(clean_orders_df: DataFrame) -> DataFrame:
    """Derive deterministic temporal and operational SLA attributes in IST."""
    launch_ts = F.to_timestamp(F.lit(LAUNCH_TIMESTAMP_IST), "yyyy-MM-dd HH:mm:ss").cast(
        "timestamp_ntz"
    )
    start_date = F.to_date(F.lit(DATASET_START_DATE_STR), "yyyy-MM-dd")

    return (
        clean_orders_df.withColumn("order_date_ist", F.to_date(F.col("created_at_ist")))
        .withColumn("hour_ist", F.hour(F.col("created_at_ist")))
        .withColumn(
            "is_night",
            (F.col("hour_ist") >= F.lit(NIGHT_START_HOUR))
            & (F.col("hour_ist") < F.lit(NIGHT_END_HOUR)),
        )
        .withColumn(
            "day_part",
            F.when(
                (F.col("hour_ist") >= F.lit(NIGHT_START_HOUR))
                & (F.col("hour_ist") < F.lit(NIGHT_END_HOUR)),
                F.lit("Night"),
            ).otherwise(F.lit("Day")),
        )
        .withColumn("since_launch", F.col("created_at_ist") >= launch_ts)
        .withColumn(
            "week_number",
            F.floor(F.datediff(F.col("order_date_ist"), start_date) / F.lit(7)) + F.lit(1),
        )
        .withColumn("day_of_week", F.date_format(F.col("order_date_ist"), "EEE"))
        .withColumn(
            "is_on_time",
            F.when(
                F.col("status") == F.lit(STATUS_DELIVERED),
                F.col("delivered_minutes") <= F.col("promised_minutes"),
            ).otherwise(F.lit(None).cast("boolean")),
        )
        .withColumn(
            "delivery_delay_minutes",
            F.when(
                F.col("status") == F.lit(STATUS_DELIVERED),
                F.col("delivered_minutes") - F.col("promised_minutes"),
            ).otherwise(F.lit(None).cast("double")),
        )
    )
