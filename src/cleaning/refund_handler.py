"""Refund linkage and original-order timestamp/city attribution."""

from __future__ import annotations

from pyspark.sql import DataFrame
from pyspark.sql import functions as F

from src.utils.constants import (
    LAUNCH_TIMESTAMP_IST,
    NIGHT_END_HOUR,
    NIGHT_START_HOUR,
    STATUS_REFUNDED,
)


def extract_and_link_refunds(
    dedup_non_test_orders: DataFrame,
) -> tuple[DataFrame, DataFrame, DataFrame]:
    """Separate refund adjustment rows and link them 1-to-1 to original orders.

    Attribution rule:
    - Each refund order_id (`<orig_id>-R`) is joined to its original order in `clean_orders`.
    - Refunds are classified as night/day and since-launch using the *original order's*
      `created_at_ist` and `city_clean`, preventing post-delivery refund timestamps from
      cross-contaminating day/night or pre/post-launch metrics.

    Returns:
        (clean_orders_df, linked_refunds_df, orphan_refund_exceptions_df)
    """
    refund_rows = dedup_non_test_orders.filter(F.col("status") == F.lit(STATUS_REFUNDED))
    clean_orders = dedup_non_test_orders.filter(F.col("status") != F.lit(STATUS_REFUNDED))

    refund_prep = refund_rows.withColumn(
        "original_order_id", F.regexp_replace(F.col("order_id"), r"-R$", "")
    ).select(
        F.col("order_id").alias("refund_order_id"),
        F.col("original_order_id"),
        F.col("customer_id").alias("refund_customer_id"),
        F.col("city_clean").alias("refund_city"),
        F.col("created_at_ist").alias("refund_created_at_ist"),
        F.col("source_system").alias("refund_source_system"),
        F.col("gmv").alias("refund_gmv_raw"),
        F.abs(F.col("gmv")).alias("refund_amount"),
    )

    orig_lookup = clean_orders.select(
        F.col("order_id").alias("_orig_order_id"),
        F.col("city_clean").alias("original_city"),
        F.col("created_at_ist").alias("original_created_at_ist"),
        F.col("status").alias("original_status"),
        F.col("gmv").alias("original_gmv"),
    )

    joined = refund_prep.join(
        orig_lookup,
        refund_prep["original_order_id"] == orig_lookup["_orig_order_id"],
        how="left",
    )

    orphan_exceptions = joined.filter(F.col("_orig_order_id").isNull()).select(
        F.col("refund_order_id").alias("record_id"),
        F.lit("ORPHAN_REFUND").alias("exception_type"),
        F.concat_ws("|", F.col("original_order_id"), F.col("refund_amount").cast("string")).alias(
            "details"
        ),
    )

    launch_ts = F.to_timestamp(F.lit(LAUNCH_TIMESTAMP_IST), "yyyy-MM-dd HH:mm:ss").cast(
        "timestamp_ntz"
    )
    linked_refunds = (
        joined.filter(F.col("_orig_order_id").isNotNull())
        .drop("_orig_order_id")
        .withColumn("original_hour_ist", F.hour(F.col("original_created_at_ist")))
        .withColumn(
            "original_is_night",
            (F.col("original_hour_ist") >= NIGHT_START_HOUR)
            & (F.col("original_hour_ist") < NIGHT_END_HOUR),
        )
        .withColumn(
            "original_since_launch",
            F.col("original_created_at_ist") >= launch_ts,
        )
        .withColumn(
            "is_full_refund",
            F.abs(F.col("refund_amount") - F.col("original_gmv")) < F.lit(0.01),
        )
    )

    return clean_orders, linked_refunds, orphan_exceptions
