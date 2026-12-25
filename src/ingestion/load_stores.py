"""Ingest stores.csv and cost_rider_by_hour.csv into Spark DataFrames."""

from __future__ import annotations

from pathlib import Path

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import BooleanType, DoubleType, IntegerType, StringType, StructField, StructType

STORES_SCHEMA = StructType(
    [
        StructField("store_id", StringType(), nullable=False),
        StructField("city", StringType(), nullable=False),
        StructField("night_enabled", BooleanType(), nullable=False),
    ]
)

HOURLY_RIDER_COST_SCHEMA = StructType(
    [
        StructField("hour", IntegerType(), nullable=False),
        StructField("rider_cost_per_order", DoubleType(), nullable=False),
    ]
)


def load_raw_stores(spark: SparkSession, raw_data_dir: Path, batch_id: str) -> DataFrame:
    """Read stores.csv with explicit schema."""
    csv_path = raw_data_dir / "stores.csv"
    if not csv_path.exists():
        raise FileNotFoundError(f"Stores source file not found: {csv_path}")
    df = (
        spark.read.option("header", "true")
        .option("mode", "FAILFAST")
        .schema(STORES_SCHEMA)
        .csv(str(csv_path))
    )
    return df.withColumn("ingestion_batch_id", F.lit(batch_id))


def load_hourly_rider_costs(spark: SparkSession, raw_data_dir: Path) -> DataFrame:
    """Read cost_rider_by_hour.csv with explicit schema and completeness check."""
    csv_path = raw_data_dir / "cost_rider_by_hour.csv"
    if not csv_path.exists():
        raise FileNotFoundError(f"Hourly rider cost file not found: {csv_path}")
    df = (
        spark.read.option("header", "true")
        .option("mode", "FAILFAST")
        .schema(HOURLY_RIDER_COST_SCHEMA)
        .csv(str(csv_path))
    )
    hour_count = df.select("hour").distinct().count()
    if hour_count != 24:
        raise ValueError(f"Expected 24 hourly rider cost rows (0-23), found {hour_count}")
    return df
