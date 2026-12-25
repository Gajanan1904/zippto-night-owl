"""Data quality validation, exception reporting, and audit log generation."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import IntegerType, StringType, StructField, StructType, TimestampNTZType

from src.utils.constants import IST_TIMEZONE, STATUS_DELIVERED, STATUS_REFUNDED

AUDIT_SCHEMA = StructType(
    [
        StructField("batch_id", StringType(), nullable=False),
        StructField("stage_name", StringType(), nullable=False),
        StructField("source_table", StringType(), nullable=False),
        StructField("original_row_count", IntegerType(), nullable=False),
        StructField("processed_row_count", IntegerType(), nullable=False),
        StructField("removed_row_count", IntegerType(), nullable=False),
        StructField("removal_reason", StringType(), nullable=False),
        StructField("validation_result", StringType(), nullable=False),
        StructField("recorded_at_ist", TimestampNTZType(), nullable=False),
    ]
)

EXCEPTION_SCHEMA = StructType(
    [
        StructField("batch_id", StringType(), nullable=False),
        StructField("record_id", StringType(), nullable=False),
        StructField("exception_type", StringType(), nullable=False),
        StructField("details", StringType(), nullable=False),
        StructField("recorded_at_ist", TimestampNTZType(), nullable=False),
    ]
)


@dataclass(frozen=True)
class AuditRecord:
    """Single cleaning/validation audit entry."""

    batch_id: str
    stage_name: str
    source_table: str
    original_row_count: int
    processed_row_count: int
    removed_row_count: int
    removal_reason: str
    validation_result: str


def build_audit_dataframe(
    spark: SparkSession,
    records: list[AuditRecord],
) -> DataFrame:
    """Convert audit records into a typed Spark DataFrame with IST timestamp."""
    now_ist = datetime.now(ZoneInfo(IST_TIMEZONE)).replace(tzinfo=None)
    rows = [
        (
            r.batch_id,
            r.stage_name,
            r.source_table,
            r.original_row_count,
            r.processed_row_count,
            r.removed_row_count,
            r.removal_reason,
            r.validation_result,
            now_ist,
        )
        for r in records
    ]
    return spark.createDataFrame(rows, schema=AUDIT_SCHEMA)


def validate_orders_and_collect_exceptions(
    spark: SparkSession,
    batch_id: str,
    orders_df: DataFrame,
    customers_df: DataFrame,
    stores_df: DataFrame,
    riders_df: DataFrame,
    extra_exception_dfs: list[DataFrame] | None = None,
) -> tuple[DataFrame, DataFrame]:
    """Validate non-test deduplicated orders against domain rules and dimensions.

    Never silently discards invalid records; logs all violations to `etl_exceptions`
    and returns `(valid_orders_df, exceptions_df)`.
    """
    now_ist = datetime.now(ZoneInfo(IST_TIMEZONE)).replace(tzinfo=None)

    # Single-pass broadcast dimension check + rule validation (avoids 7x full table scans)
    cust_ref = F.broadcast(customers_df.select(F.col("customer_id").alias("_fk_cust")).distinct())
    store_ref = F.broadcast(stores_df.select(F.col("store_id").alias("_fk_store")).distinct())
    rider_ref = F.broadcast(riders_df.select(F.col("rider_id").alias("_fk_rider")).distinct())

    checked = (
        orders_df.join(cust_ref, orders_df["customer_id"] == cust_ref["_fk_cust"], "left")
        .join(store_ref, orders_df["store_id"] == store_ref["_fk_store"], "left")
        .join(rider_ref, orders_df["rider_id"] == rider_ref["_fk_rider"], "left")
        .withColumn("_bad_ts", F.col("created_at_ist").isNull())
        .withColumn("_bad_city", F.col("city_clean").isNull())
        .withColumn("_bad_cust", F.col("_fk_cust").isNull())
        .withColumn("_bad_store", F.col("_fk_store").isNull())
        .withColumn("_bad_rider", F.col("_fk_rider").isNull())
        .withColumn(
            "_bad_fin",
            ((F.col("status") != F.lit(STATUS_REFUNDED)) & (F.col("gmv") <= 0))
            | ((F.col("status") == F.lit(STATUS_REFUNDED)) & (F.col("gmv") >= 0))
            | (F.col("discount") < 0)
            | (F.col("delivery_fee") < 0)
            | ((F.col("status") != F.lit(STATUS_REFUNDED)) & (F.col("discount") > F.col("gmv"))),
        )
        .withColumn(
            "_bad_dur",
            (F.col("status") == F.lit(STATUS_DELIVERED))
            & (F.col("delivered_minutes").isNull() | (F.col("delivered_minutes") <= 0)),
        )
        .withColumn(
            "_has_fatal_error",
            F.col("_bad_ts")
            | F.col("_bad_city")
            | F.col("_bad_cust")
            | F.col("_bad_store")
            | F.col("_bad_rider")
            | F.col("_bad_fin")
            | F.col("_bad_dur"),
        )
    )
    checked.cache()

    err_struct_array = F.array(
        F.when(
            F.col("_bad_ts"),
            F.struct(
                F.lit("INVALID_TIMESTAMP").alias("exception_type"),
                F.concat_ws("|", F.col("source_system"), F.col("created_at_raw")).alias("details"),
            ),
        ),
        F.when(
            F.col("_bad_city"),
            F.struct(
                F.lit("UNMAPPED_CITY").alias("exception_type"),
                F.col("city").alias("details"),
            ),
        ),
        F.when(
            F.col("_bad_cust"),
            F.struct(
                F.lit("ORPHAN_CUSTOMER_FK").alias("exception_type"),
                F.col("customer_id").alias("details"),
            ),
        ),
        F.when(
            F.col("_bad_store"),
            F.struct(
                F.lit("ORPHAN_STORE_FK").alias("exception_type"),
                F.col("store_id").alias("details"),
            ),
        ),
        F.when(
            F.col("_bad_rider"),
            F.struct(
                F.lit("ORPHAN_RIDER_FK").alias("exception_type"),
                F.col("rider_id").alias("details"),
            ),
        ),
        F.when(
            F.col("_bad_fin"),
            F.struct(
                F.lit("INVALID_FINANCIAL_VALUE").alias("exception_type"),
                F.concat_ws(
                    "|",
                    F.col("status"),
                    F.col("gmv").cast("string"),
                    F.col("discount").cast("string"),
                    F.col("delivery_fee").cast("string"),
                ).alias("details"),
            ),
        ),
        F.when(
            F.col("_bad_dur"),
            F.struct(
                F.lit("MISSING_DELIVERY_DURATION").alias("exception_type"),
                F.coalesce(F.col("delivered_minutes").cast("string"), F.lit("NULL")).alias(
                    "details"
                ),
            ),
        ),
    )

    core_exceptions = (
        checked.filter(F.col("_has_fatal_error"))
        .select(
            F.col("order_id").alias("record_id"),
            F.explode(F.filter(err_struct_array, lambda x: x.isNotNull())).alias("err"),
        )
        .select(
            "record_id",
            F.col("err.exception_type").alias("exception_type"),
            F.col("err.details").alias("details"),
        )
    )

    all_exceptions = core_exceptions
    if extra_exception_dfs:
        for part in extra_exception_dfs:
            all_exceptions = all_exceptions.unionByName(part)

    exceptions_df = (
        all_exceptions.withColumn("batch_id", F.lit(batch_id))
        .withColumn("recorded_at_ist", F.lit(now_ist).cast(TimestampNTZType()))
        .select("batch_id", "record_id", "exception_type", "details", "recorded_at_ist")
    )

    valid_orders = checked.filter(~F.col("_has_fatal_error")).drop(
        "_fk_cust",
        "_fk_store",
        "_fk_rider",
        "_bad_ts",
        "_bad_city",
        "_bad_cust",
        "_bad_store",
        "_bad_rider",
        "_bad_fin",
        "_bad_dur",
        "_has_fatal_error",
    )

    return valid_orders, exceptions_df
