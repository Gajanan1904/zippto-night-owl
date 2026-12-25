"""Customer-level metrics for night retention, overlap, and repeat behavior."""

from __future__ import annotations

from pyspark.sql import DataFrame
from pyspark.sql import functions as F


def build_customer_metrics(
    customers_df: DataFrame,
    experiments_df: DataFrame,
    order_profitability_df: DataFrame,
) -> DataFrame:
    """Summarize order frequency, GMV, and contribution per customer (keeping 0-order users)."""
    cust_orders = order_profitability_df.groupBy("customer_id").agg(
        F.count("*").alias("total_orders_16w"),
        F.sum(F.when(F.col("since_launch"), 1).otherwise(0)).alias("since_launch_orders"),
        F.sum(F.when(F.col("since_launch") & F.col("is_night"), 1).otherwise(0)).alias(
            "night_orders_since_launch"
        ),
        F.sum(F.when(F.col("since_launch") & (~F.col("is_night")), 1).otherwise(0)).alias(
            "day_orders_since_launch"
        ),
        F.sum(F.when((~F.col("since_launch")), 1).otherwise(0)).alias("pre_launch_orders"),
        F.round(
            F.sum(
                F.when(F.col("since_launch") & F.col("is_night"), F.col("gmv")).otherwise(0.0)
            ),
            2,
        ).alias("night_gmv_since_launch"),
        F.round(
            F.sum(
                F.when(
                    F.col("since_launch") & F.col("is_night"), F.col("variable_contribution")
                ).otherwise(0.0)
            ),
            2,
        ).alias("night_variable_contribution"),
        F.round(
            F.sum(
                F.when(
                    F.col("since_launch") & F.col("is_night"), F.col("total_contribution")
                ).otherwise(0.0)
            ),
            2,
        ).alias("night_allocated_contribution"),
        F.round(F.sum("gmv"), 2).alias("total_gmv_16w"),
    )

    return (
        customers_df.select("customer_id", "city", "signup_date")
        .join(experiments_df.select("customer_id", "experiment_group", "assigned_at"), on="customer_id", how="left")
        .join(cust_orders, on="customer_id", how="left")
        .fillna(
            {
                "total_orders_16w": 0,
                "since_launch_orders": 0,
                "night_orders_since_launch": 0,
                "day_orders_since_launch": 0,
                "pre_launch_orders": 0,
                "night_gmv_since_launch": 0.0,
                "night_variable_contribution": 0.0,
                "night_allocated_contribution": 0.0,
                "total_gmv_16w": 0.0,
            }
        )
        .withColumn("is_night_active", F.col("night_orders_since_launch") >= 1)
        .withColumn("is_night_repeat", F.col("night_orders_since_launch") >= 2)
        .withColumn(
            "customer_segment",
            F.when(
                (F.col("night_orders_since_launch") > 0) & (F.col("day_orders_since_launch") > 0),
                F.lit("Night + Day"),
            )
            .when(F.col("night_orders_since_launch") > 0, F.lit("Night Only"))
            .when(F.col("day_orders_since_launch") > 0, F.lit("Day Only"))
            .otherwise(F.lit("Inactive Since Launch")),
        )
    )
