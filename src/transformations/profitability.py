"""Unit economics, store-night fixed-cost allocation, and city/hour Gold aggregations."""

from __future__ import annotations

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

from src.utils.constants import (
    DATASET_END_DATE_STR,
    LAUNCH_DATE_STR,
    STATUS_DELIVERED,
)


def build_order_profitability(
    orders_enriched_df: DataFrame,
    refunds_df: DataFrame,
    stores_df: DataFrame,
    hourly_rider_costs_df: DataFrame,
    cost_sheet: dict,
) -> DataFrame:
    """Calculate order-level revenue, variable costs, and refund-attribution metrics for DELIVERED orders.

    Follows cost_sheet.json strictly:
        net_revenue = gross_margin_on_goods * (gmv - discount) + delivery_fee
        variable_contribution = net_revenue - rider_cost - packaging_cost
    Fixed night store costs are joined at store-night granularity in `build_store_night_economics`
    so zero-order store-nights are never omitted.
    """
    gross_margin = float(cost_sheet["gross_margin_on_goods"])
    packaging_cost = float(cost_sheet["packaging_cost_per_order"])
    night_store_cost = float(cost_sheet["night_store_cost_per_store_per_night_inr"])

    delivered = orders_enriched_df.filter(F.col("status") == F.lit(STATUS_DELIVERED))

    # Validate hourly rider cost coverage before join
    unmatched_hours = delivered.join(
        hourly_rider_costs_df, delivered["hour_ist"] == hourly_rider_costs_df["hour"], "left_anti"
    ).count()
    if unmatched_hours > 0:
        raise ValueError(f"Found {unmatched_hours} delivered orders with missing hourly rider cost")

    refund_agg = refunds_df.groupBy("original_order_id").agg(
        F.sum("refund_amount").alias("refund_amount"),
        F.count("*").alias("refund_row_count"),
        F.max(F.col("is_full_refund").cast("int")).alias("is_full_refund_int"),
    )

    store_lookup = stores_df.select(
        F.col("store_id"),
        F.col("night_enabled"),
    )

    # Store-night order count for proportional fixed-cost display on orders (for stores with >=1 order)
    sn_counts = (
        delivered.filter(F.col("since_launch") & F.col("is_night"))
        .groupBy("store_id", "order_date_ist")
        .agg(F.count("*").alias("store_night_order_count"))
    )

    df = (
        delivered.join(
            hourly_rider_costs_df,
            delivered["hour_ist"] == hourly_rider_costs_df["hour"],
            how="inner",
        )
        .drop("hour")
        .join(refund_agg, delivered["order_id"] == refund_agg["original_order_id"], how="left")
        .drop("original_order_id")
        .join(store_lookup, on="store_id", how="left")
        .join(sn_counts, on=["store_id", "order_date_ist"], how="left")
    )

    return (
        df.withColumn("refund_amount", F.coalesce(F.col("refund_amount"), F.lit(0.0)))
        .withColumn("is_refunded", F.col("refund_amount") > F.lit(0.0))
        .withColumn("net_gmv", F.round(F.col("gmv") - F.col("refund_amount"), 2))
        .withColumn("net_goods_after_discount", F.round(F.col("gmv") - F.col("discount"), 2))
        .withColumn(
            "gross_margin_revenue",
            F.round(F.lit(gross_margin) * (F.col("gmv") - F.col("discount")), 4),
        )
        .withColumn(
            "net_revenue",
            F.round(
                F.lit(gross_margin) * (F.col("gmv") - F.col("discount")) + F.col("delivery_fee"),
                4,
            ),
        )
        .withColumn("rider_cost", F.col("rider_cost_per_order"))
        .withColumn("packaging_cost", F.lit(packaging_cost))
        .withColumn(
            "variable_contribution",
            F.round(
                F.col("net_revenue") - F.col("rider_cost") - F.col("packaging_cost"),
                4,
            ),
        )
        .withColumn(
            "allocated_night_store_cost",
            F.when(
                F.col("since_launch") & F.col("is_night") & F.col("night_enabled"),
                F.round(F.lit(night_store_cost) / F.col("store_night_order_count"), 4),
            ).otherwise(F.lit(0.0)),
        )
        .withColumn(
            "total_contribution",
            F.round(
                F.col("variable_contribution") - F.col("allocated_night_store_cost"),
                4,
            ),
        )
        .withColumn(
            "refund_adjusted_net_revenue",
            F.round(
                F.lit(gross_margin)
                * (F.col("gmv") - F.col("discount") - F.col("refund_amount"))
                + F.col("delivery_fee"),
                4,
            ),
        )
        .withColumn(
            "refund_adjusted_total_contribution",
            F.round(
                F.col("refund_adjusted_net_revenue")
                - F.col("rider_cost")
                - F.col("packaging_cost")
                - F.col("allocated_night_store_cost"),
                4,
            ),
        )
        .drop("rider_cost_per_order", "refund_row_count", "is_full_refund_int")
    )


def build_store_night_economics(
    spark: SparkSession,
    order_profitability_df: DataFrame,
    stores_df: DataFrame,
    cost_sheet: dict,
) -> DataFrame:
    """Build complete store × calendar-night matrix for night-enabled stores since launch.

    Explicitly creates every (store_id, night_date) row via cross-join so zero-order
    store-nights receive the full ₹2,300 fixed cost and are never dropped from totals.
    """
    night_store_cost = float(cost_sheet["night_store_cost_per_store_per_night_inr"])

    night_stores = stores_df.filter(F.col("night_enabled") == F.lit(True)).select(
        "store_id", "city"
    )
    date_spine = spark.sql(
        f"""
        SELECT explode(
            sequence(
                to_date('{LAUNCH_DATE_STR}'),
                to_date('{DATASET_END_DATE_STR}'),
                interval 1 day
            )
        ) AS night_date
        """
    )

    grid = night_stores.crossJoin(date_spine)

    night_orders_agg = (
        order_profitability_df.filter(F.col("since_launch") & F.col("is_night"))
        .groupBy("store_id", F.col("order_date_ist").alias("night_date"))
        .agg(
            F.count("*").alias("night_orders"),
            F.round(F.sum("gmv"), 2).alias("gross_gmv"),
            F.round(F.sum("refund_amount"), 2).alias("refund_amount"),
            F.round(F.sum("net_gmv"), 2).alias("net_gmv"),
            F.round(F.sum("discount"), 2).alias("discounts"),
            F.round(F.sum("delivery_fee"), 2).alias("delivery_fees"),
            F.round(F.sum("net_revenue"), 2).alias("net_revenue"),
            F.round(F.sum("rider_cost"), 2).alias("rider_cost"),
            F.round(F.sum("packaging_cost"), 2).alias("packaging_cost"),
            F.round(F.sum("variable_contribution"), 2).alias("variable_contribution"),
            F.sum(F.when(F.col("is_on_time"), 1).otherwise(0)).alias("on_time_orders"),
        )
    )

    return (
        grid.join(night_orders_agg, on=["store_id", "night_date"], how="left")
        .withColumn("night_orders", F.coalesce(F.col("night_orders"), F.lit(0)).cast("int"))
        .withColumn("is_zero_order_store_night", F.col("night_orders") == F.lit(0))
        .withColumn("gross_gmv", F.coalesce(F.col("gross_gmv"), F.lit(0.0)))
        .withColumn("refund_amount", F.coalesce(F.col("refund_amount"), F.lit(0.0)))
        .withColumn("net_gmv", F.coalesce(F.col("net_gmv"), F.lit(0.0)))
        .withColumn("discounts", F.coalesce(F.col("discounts"), F.lit(0.0)))
        .withColumn("delivery_fees", F.coalesce(F.col("delivery_fees"), F.lit(0.0)))
        .withColumn("net_revenue", F.coalesce(F.col("net_revenue"), F.lit(0.0)))
        .withColumn("rider_cost", F.coalesce(F.col("rider_cost"), F.lit(0.0)))
        .withColumn("packaging_cost", F.coalesce(F.col("packaging_cost"), F.lit(0.0)))
        .withColumn(
            "variable_contribution", F.coalesce(F.col("variable_contribution"), F.lit(0.0))
        )
        .withColumn("on_time_orders", F.coalesce(F.col("on_time_orders"), F.lit(0)).cast("int"))
        .withColumn("night_store_fixed_cost", F.lit(night_store_cost))
        .withColumn(
            "total_contribution",
            F.round(F.col("variable_contribution") - F.col("night_store_fixed_cost"), 2),
        )
        .withColumn(
            "contribution_per_order",
            F.when(
                F.col("night_orders") > 0,
                F.round(F.col("total_contribution") / F.col("night_orders"), 2),
            ).otherwise(F.lit(None).cast("double")),
        )
    )


def build_city_profitability(
    order_profitability_df: DataFrame,
    store_night_economics_df: DataFrame,
) -> DataFrame:
    """Aggregate since-launch city profitability separately for Night and Day."""
    since_orders = order_profitability_df.filter(F.col("since_launch"))

    order_city_agg = since_orders.groupBy(
        F.col("city_clean").alias("city"),
        "day_part",
        "is_night",
    ).agg(
        F.count("*").alias("delivered_orders"),
        F.countDistinct("customer_id").alias("unique_customers"),
        F.round(F.sum("gmv"), 2).alias("gross_gmv"),
        F.round(F.sum("refund_amount"), 2).alias("refund_amount"),
        F.round(F.sum("net_gmv"), 2).alias("net_gmv"),
        F.round(F.sum("discount"), 2).alias("discounts"),
        F.round(F.sum("delivery_fee"), 2).alias("delivery_fees"),
        F.round(F.sum("net_revenue"), 2).alias("net_revenue"),
        F.round(F.sum("rider_cost"), 2).alias("rider_cost"),
        F.round(F.sum("packaging_cost"), 2).alias("packaging_cost"),
        F.round(F.sum("variable_contribution"), 2).alias("variable_contribution"),
        F.sum(F.when(F.col("is_on_time"), 1).otherwise(0)).alias("on_time_orders"),
        F.round(F.avg("gmv"), 2).alias("aov"),
    )

    city_store_fixed = (
        store_night_economics_df.groupBy("city")
        .agg(
            F.count("*").alias("store_nights"),
            F.round(F.sum("night_store_fixed_cost"), 2).alias("night_store_fixed_cost"),
        )
        .withColumn("is_night", F.lit(True))
    )

    return (
        order_city_agg.join(city_store_fixed, on=["city", "is_night"], how="left")
        .withColumn("store_nights", F.coalesce(F.col("store_nights"), F.lit(0)).cast("int"))
        .withColumn(
            "night_store_fixed_cost", F.coalesce(F.col("night_store_fixed_cost"), F.lit(0.0))
        )
        .withColumn(
            "total_contribution",
            F.round(F.col("variable_contribution") - F.col("night_store_fixed_cost"), 2),
        )
        .withColumn(
            "contribution_per_order",
            F.round(F.col("total_contribution") / F.col("delivered_orders"), 2),
        )
        .withColumn(
            "on_time_pct",
            F.round(F.col("on_time_orders") * F.lit(100.0) / F.col("delivered_orders"), 2),
        )
        .withColumn(
            "refund_rate_pct",
            F.round(F.col("refund_amount") * F.lit(100.0) / F.col("gross_gmv"), 2),
        )
    )


def build_hourly_profitability(
    order_profitability_df: DataFrame,
    store_night_economics_df: DataFrame,
) -> DataFrame:
    """Aggregate since-launch economics by city and IST hour.

    For night hours (0–3), fixed store-night costs cannot be uniquely attributed to a single hour
    without an allocation rule; we report variable contribution explicitly and also show pro-rata
    per-order fixed-cost allocation (`allocated_night_store_cost`) alongside order counts.
    """
    since_orders = order_profitability_df.filter(F.col("since_launch"))
    return (
        since_orders.groupBy(
            F.col("city_clean").alias("city"),
            "hour_ist",
            "day_part",
            "is_night",
        )
        .agg(
            F.count("*").alias("delivered_orders"),
            F.round(F.sum("gmv"), 2).alias("gross_gmv"),
            F.round(F.sum("refund_amount"), 2).alias("refund_amount"),
            F.round(F.sum("net_gmv"), 2).alias("net_gmv"),
            F.round(F.sum("discount"), 2).alias("discounts"),
            F.round(F.sum("delivery_fee"), 2).alias("delivery_fees"),
            F.round(F.sum("net_revenue"), 2).alias("net_revenue"),
            F.round(F.sum("rider_cost"), 2).alias("rider_cost"),
            F.round(F.sum("packaging_cost"), 2).alias("packaging_cost"),
            F.round(F.sum("variable_contribution"), 2).alias("variable_contribution"),
            F.round(F.sum("allocated_night_store_cost"), 2).alias("allocated_night_store_cost"),
            F.round(F.sum("total_contribution"), 2).alias("total_contribution"),
            F.sum(F.when(F.col("is_on_time"), 1).otherwise(0)).alias("on_time_orders"),
        )
        .withColumn(
            "variable_contribution_per_order",
            F.round(F.col("variable_contribution") / F.col("delivered_orders"), 2),
        )
        .withColumn(
            "total_contribution_per_order",
            F.round(F.col("total_contribution") / F.col("delivered_orders"), 2),
        )
        .withColumn(
            "on_time_pct",
            F.round(F.col("on_time_orders") * F.lit(100.0) / F.col("delivered_orders"), 2),
        )
    )
