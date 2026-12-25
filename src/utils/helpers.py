"""Shared utility helpers for Spark session creation, config loading, and formatting."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

from config.settings import Settings


def load_cost_sheet(raw_data_dir: Path) -> dict[str, Any]:
    """Load and validate cost_sheet.json parameters."""
    cost_path = raw_data_dir / "cost_sheet.json"
    if not cost_path.exists():
        raise FileNotFoundError(f"Missing required cost configuration: {cost_path}")
    with cost_path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)

    required_keys = {
        "gross_margin_on_goods",
        "packaging_cost_per_order",
        "night_store_cost_per_store_per_night_inr",
    }
    missing = required_keys - set(data.keys())
    if missing:
        raise ValueError(f"cost_sheet.json missing required keys: {sorted(missing)}")
    return data


def validate_raw_files_present(raw_data_dir: Path, required_files: tuple[str, ...]) -> None:
    """Ensure all expected source files exist and are non-empty before ingestion."""
    missing_or_empty: list[str] = []
    for filename in required_files:
        fp = raw_data_dir / filename
        if not fp.exists() or fp.stat().st_size == 0:
            missing_or_empty.append(filename)
    if missing_or_empty:
        raise FileNotFoundError(
            f"Missing or empty raw dataset files in {raw_data_dir}: {missing_or_empty}"
        )


def build_spark_session(settings: Settings):
    """Create a deterministic local PySpark session configured for Windows 11."""
    from pyspark.sql import SparkSession

    if settings.spark.java_home and Path(settings.spark.java_home).exists():
        os.environ["JAVA_HOME"] = settings.spark.java_home

    local_hadoop = settings.project_root / "hadoop"
    if (local_hadoop / "bin" / "winutils.exe").exists():
        hadoop_home = local_hadoop
    elif settings.spark.hadoop_home and (Path(settings.spark.hadoop_home) / "bin" / "winutils.exe").exists():
        hadoop_home = Path(settings.spark.hadoop_home)
    else:
        hadoop_home = Path(settings.spark.hadoop_home) if settings.spark.hadoop_home else None

    if hadoop_home and hadoop_home.exists():
        os.environ["HADOOP_HOME"] = str(hadoop_home)
        hadoop_bin = str(hadoop_home / "bin")
        if hadoop_bin not in os.environ.get("PATH", ""):
            os.environ["PATH"] = hadoop_bin + os.pathsep + os.environ.get("PATH", "")

    os.environ["PYSPARK_PYTHON"] = sys.executable
    os.environ["PYSPARK_DRIVER_PYTHON"] = sys.executable

    builder = (
        SparkSession.builder.appName(settings.spark.app_name)
        .master(settings.spark.master)
        .config("spark.driver.host", "127.0.0.1")
        .config("spark.driver.bindAddress", "127.0.0.1")
        .config("spark.driver.memory", settings.spark.driver_memory)
        .config("spark.sql.session.timeZone", settings.spark.timezone)
        .config("spark.sql.execution.arrow.pyspark.enabled", "true")
        .config("spark.sql.shuffle.partitions", "8")
        .config("spark.sql.adaptive.enabled", "true")
        .config("spark.ui.enabled", "false")
    )
    if hadoop_home and (hadoop_home / "bin" / "hadoop.dll").exists():
        lib_path = str((hadoop_home / "bin").resolve())
        builder = builder.config("spark.driver.extraLibraryPath", lib_path).config(
            "spark.hadoop.hadoop.home.dir", str(hadoop_home.resolve())
        )

    if settings.spark.postgres_jdbc_jar.exists():
        jar_uri = str(settings.spark.postgres_jdbc_jar.resolve())
        builder = builder.config("spark.jars", jar_uri).config(
            "spark.driver.extraClassPath", jar_uri
        )

    spark = builder.getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    return spark
