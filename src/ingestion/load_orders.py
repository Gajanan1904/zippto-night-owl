"""Ingest raw orders.csv into a Bronze PySpark DataFrame with explicit schema."""

from __future__ import annotations

from pathlib import Path

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import (
    BooleanType,
    DoubleType,
    IntegerType,
    StringType,
    StructField,
    StructType,
)

from src.utils.constants import EXPECTED_ORDERS_COLUMNS

RAW_ORDERS_SCHEMA = StructType(
    [
        StructField("order_id", StringType(), nullable=False),
        StructField("customer_id", StringType(), nullable=False),
        StructField("store_id", StringType(), nullable=False),
        StructField("rider_id", StringType(), nullable=False),
        StructField("city", StringType(), nullable=False),
        StructField("created_at", StringType(), nullable=False),
        StructField("source_system", StringType(), nullable=False),
        StructField("status", StringType(), nullable=False),
        StructField("gmv", DoubleType(), nullable=False),
        StructField("discount", DoubleType(), nullable=False),
        StructField("delivery_fee", DoubleType(), nullable=False),
        StructField("promo_code", StringType(), nullable=True),
        StructField("promised_minutes", IntegerType(), nullable=False),
        StructField("delivered_minutes", DoubleType(), nullable=True),
        StructField("is_test", BooleanType(), nullable=False),
    ]
)


def load_raw_orders(
    spark: SparkSession,
    raw_data_dir: Path,
    batch_id: str,
) -> DataFrame:
    """Read raw orders.csv with explicit schema and attach Bronze metadata."""
    csv_path = raw_data_dir / "orders.csv"
    if not csv_path.exists():
        raise FileNotFoundError(f"Orders source file not found: {csv_path}")

    header_df = spark.read.option("header", "true").csv(str(csv_path)).limit(0)
    actual_cols = tuple(header_df.columns)
    if actual_cols != EXPECTED_ORDERS_COLUMNS:
        raise ValueError(
            f"Unexpected columns in orders.csv. Expected {EXPECTED_ORDERS_COLUMNS}, got {actual_cols}"
        )

    df = (
        spark.read.option("header", "true")
        .option("mode", "FAILFAST")
        .option("emptyValue", None)
        .option("nullValue", "")
        .schema(RAW_ORDERS_SCHEMA)
        .csv(str(csv_path))
    )

    return (
        df.withColumn("raw_row_seq", F.monotonically_increasing_id())
        .withColumn("ingestion_batch_id", F.lit(batch_id))
        .withColumn("source_file", F.lit("orders.csv"))
        .withColumn("ingested_at_ist", F.current_timestamp())
    )
