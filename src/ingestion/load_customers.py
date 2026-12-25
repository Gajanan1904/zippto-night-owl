"""Ingest customers.csv and riders.csv dimension files into Spark DataFrames."""

from __future__ import annotations

from pathlib import Path

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import DateType, StringType, StructField, StructType

CUSTOMERS_SCHEMA = StructType(
    [
        StructField("customer_id", StringType(), nullable=False),
        StructField("city", StringType(), nullable=False),
        StructField("signup_date", DateType(), nullable=False),
    ]
)

RIDERS_SCHEMA = StructType(
    [
        StructField("rider_id", StringType(), nullable=False),
        StructField("city", StringType(), nullable=False),
    ]
)


def load_raw_customers(spark: SparkSession, raw_data_dir: Path, batch_id: str) -> DataFrame:
    """Read customers.csv with explicit schema."""
    csv_path = raw_data_dir / "customers.csv"
    if not csv_path.exists():
        raise FileNotFoundError(f"Customers source file not found: {csv_path}")
    df = (
        spark.read.option("header", "true")
        .option("mode", "FAILFAST")
        .option("dateFormat", "yyyy-MM-dd")
        .schema(CUSTOMERS_SCHEMA)
        .csv(str(csv_path))
    )
    return df.withColumn("ingestion_batch_id", F.lit(batch_id))


def load_raw_riders(spark: SparkSession, raw_data_dir: Path, batch_id: str) -> DataFrame:
    """Read riders.csv with explicit schema."""
    csv_path = raw_data_dir / "riders.csv"
    if not csv_path.exists():
        raise FileNotFoundError(f"Riders source file not found: {csv_path}")
    df = (
        spark.read.option("header", "true")
        .option("mode", "FAILFAST")
        .schema(RIDERS_SCHEMA)
        .csv(str(csv_path))
    )
    return df.withColumn("ingestion_batch_id", F.lit(batch_id))
