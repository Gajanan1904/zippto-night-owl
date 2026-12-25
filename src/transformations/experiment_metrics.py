"""Intention-to-Treat (ITT) experiment metrics retaining all assigned customers."""

from __future__ import annotations

from pyspark.sql import DataFrame
from pyspark.sql import functions as F


def build_experiment_results(customer_metrics_df: DataFrame) -> DataFrame:
    """Compute ITT summary by experiment_group across all assigned users (including 0-order users)."""
    return (
        customer_metrics_df.filter(F.col("experiment_group").isNotNull())
        .groupBy("experiment_group")
        .agg(
            F.count("*").alias("assigned_users"),
            F.sum(F.when(F.col("is_night_active"), 1).otherwise(0)).alias("night_active_users"),
            F.sum(F.when(F.col("is_night_repeat"), 1).otherwise(0)).alias("night_repeat_users"),
            F.sum("night_orders_since_launch").alias("night_orders"),
            F.round(F.sum("night_gmv_since_launch"), 2).alias("night_gmv"),
            F.round(F.sum("night_variable_contribution"), 2).alias("night_variable_contribution"),
            F.round(F.sum("night_allocated_contribution"), 2).alias("night_allocated_contribution"),
            F.sum("day_orders_since_launch").alias("day_orders"),
        )
        .withColumn(
            "night_orders_per_assigned_user",
            F.round(F.col("night_orders") / F.col("assigned_users"), 6),
        )
        .withColumn(
            "night_conversion_rate_pct",
            F.round(F.col("night_active_users") * F.lit(100.0) / F.col("assigned_users"), 4),
        )
        .withColumn(
            "night_repeat_rate_among_active_pct",
            F.when(
                F.col("night_active_users") > 0,
                F.round(F.col("night_repeat_users") * F.lit(100.0) / F.col("night_active_users"), 4),
            ).otherwise(F.lit(0.0)),
        )
        .withColumn(
            "night_gmv_per_assigned_user",
            F.round(F.col("night_gmv") / F.col("assigned_users"), 4),
        )
        .withColumn(
            "night_var_contrib_per_assigned_user",
            F.round(F.col("night_variable_contribution") / F.col("assigned_users"), 4),
        )
    )
