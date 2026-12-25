"""Ingest experiment_assignment.csv into a Spark DataFrame."""

from __future__ import annotations

from pathlib import Path

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import DateType, StringType, StructField, StructType

EXPERIMENT_SCHEMA = StructType(
    [
        StructField("customer_id", StringType(), nullable=False),
        StructField("experiment_group", StringType(), nullable=False),
        StructField("assigned_at", DateType(), nullable=False),
    ]
)


def load_raw_experiments(spark: SparkSession, raw_data_dir: Path, batch_id: str) -> DataFrame:
    """Read experiment_assignment.csv with explicit schema."""
    csv_path = raw_data_dir / "experiment_assignment.csv"
    if not csv_path.exists():
        raise FileNotFoundError(f"Experiment assignment file not found: {csv_path}")
    df = (
        spark.read.option("header", "true")
        .option("mode", "FAILFAST")
        .option("dateFormat", "yyyy-MM-dd")
        .schema(EXPERIMENT_SCHEMA)
        .csv(str(csv_path))
    )
    return df.withColumn("ingestion_batch_id", F.lit(batch_id))
