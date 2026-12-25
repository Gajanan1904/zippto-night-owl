"""Deterministic transaction-level deduplication with full audit breakdown."""

from __future__ import annotations

from dataclasses import dataclass

from pyspark.sql import DataFrame, Window
from pyspark.sql import functions as F


@dataclass(frozen=True)
class DeduplicationStats:
    """Audit counts for raw duplicate detection and resolution."""

    raw_row_count: int
    unique_order_id_count: int
    total_duplicates_removed: int
    exact_row_duplicates_removed: int
    raw_conflicting_duplicates_removed: int
    post_norm_business_conflicts: int


def deduplicate_orders(df: DataFrame) -> tuple[DataFrame, DataFrame, DeduplicationStats]:
    """Deduplicate orders deterministically after city & IST timestamp standardization.

    Distinguishes:
    1. Exact full-row duplicates (identical across all 15 source columns).
    2. Raw-conflicting duplicates (same order_id, differing across raw city/source/timestamp format).
    3. Post-normalization business conflicts (same order_id still differing on business attributes
       after city standardization and IST timestamp conversion).

    Tie-breaking rule keeps:
    - `app` source over `legacy_pos` (native IST canonical source),
    - non-null `delivered_minutes` over null,
    - canonical city spelling matching `city_clean`,
    - lowest `raw_row_seq` for full determinism.

    Returns:
        (dedup_df, conflict_exceptions_df, DeduplicationStats)
    """
    raw_business_cols = [
        "order_id", "customer_id", "store_id", "rider_id", "city",
        "created_at_raw", "source_system", "status", "gmv", "discount",
        "delivery_fee", "promo_code", "promised_minutes", "delivered_minutes", "is_test",
    ]
    norm_business_cols = [
        "customer_id", "store_id", "rider_id", "city_clean",
        "created_at_ist", "status", "gmv", "discount",
        "delivery_fee", "promo_code", "promised_minutes", "delivered_minutes", "is_test",
    ]

    # Step 1: Identify exact full-row duplicate count
    w_exact = Window.partitionBy(*raw_business_cols).orderBy(F.col("raw_row_seq").asc())
    df_tagged = df.withColumn("_exact_rn", F.row_number().over(w_exact))

    # Step 2: Check for post-normalization business conflicts per order_id
    business_struct = F.struct(*[F.col(c) for c in norm_business_cols])
    w_id = Window.partitionBy("order_id")
    df_tagged = df_tagged.withColumn(
        "_biz_variants", F.size(F.collect_set(business_struct).over(w_id))
    )

    # Step 3: Deterministic survivor selection per order_id
    w_dedup = Window.partitionBy("order_id").orderBy(
        F.when(F.col("source_system") == "app", F.lit(0)).otherwise(F.lit(1)).asc(),
        F.when(F.col("delivered_minutes").isNotNull(), F.lit(0)).otherwise(F.lit(1)).asc(),
        F.when(F.col("city") == F.col("city_clean"), F.lit(0)).otherwise(F.lit(1)).asc(),
        F.col("raw_row_seq").asc(),
    )
    df_ranked = df_tagged.withColumn("_dedup_rn", F.row_number().over(w_dedup))

    # Aggregate audit metrics in a single Spark pass
    metrics_row = df_ranked.agg(
        F.count("*").alias("raw_row_count"),
        F.sum(F.when(F.col("_dedup_rn") == 1, 1).otherwise(0)).alias("unique_order_id_count"),
        F.sum(F.when(F.col("_dedup_rn") > 1, 1).otherwise(0)).alias("total_duplicates_removed"),
        F.sum(F.when(F.col("_exact_rn") > 1, 1).otherwise(0)).alias("exact_row_duplicates_removed"),
        F.sum(F.when((F.col("_dedup_rn") > 1) & (F.col("_biz_variants") > 1), 1).otherwise(0)).alias(
            "post_norm_business_conflicts"
        ),
    ).collect()[0]

    raw_cnt = int(metrics_row["raw_row_count"])
    uniq_cnt = int(metrics_row["unique_order_id_count"])
    total_dups = int(metrics_row["total_duplicates_removed"])
    exact_dups = int(metrics_row["exact_row_duplicates_removed"])
    raw_conflict_dups = total_dups - exact_dups
    biz_conflicts = int(metrics_row["post_norm_business_conflicts"] or 0)

    stats = DeduplicationStats(
        raw_row_count=raw_cnt,
        unique_order_id_count=uniq_cnt,
        total_duplicates_removed=total_dups,
        exact_row_duplicates_removed=exact_dups,
        raw_conflicting_duplicates_removed=raw_conflict_dups,
        post_norm_business_conflicts=biz_conflicts,
    )

    conflict_exceptions_df = (
        df_ranked.filter(F.col("_biz_variants") > 1)
        .select(
            F.col("order_id").alias("record_id"),
            F.lit("CONFLICTING_DUPLICATE_BUSINESS_FIELDS").alias("exception_type"),
            F.concat_ws(
                "|",
                F.col("source_system"),
                F.col("city"),
                F.col("created_at_raw"),
                F.col("status"),
                F.col("gmv").cast("string"),
            ).alias("details"),
        )
    )

    dedup_df = df_ranked.filter(F.col("_dedup_rn") == 1).drop(
        "_exact_rn", "_biz_variants", "_dedup_rn"
    )
    return dedup_df, conflict_exceptions_df, stats
