"""End-to-end reproducible PySpark + PostgreSQL ETL pipeline for NIGHT OWL."""

from __future__ import annotations

import argparse
import logging
import sys
import uuid
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
from pyspark.sql import DataFrame
from pyspark.sql import functions as F

from config.logging_config import setup_logging
from config.settings import Settings, get_settings
from src.cleaning.city_standardizer import standardize_city
from src.cleaning.duplicate_handler import deduplicate_orders
from src.cleaning.refund_handler import extract_and_link_refunds
from src.cleaning.timestamp_handler import convert_timestamps_to_ist
from src.cleaning.validation import (
    AuditRecord,
    build_audit_dataframe,
    validate_orders_and_collect_exceptions,
)
from src.database.connection import apply_sql_file, ensure_database_exists, get_engine
from src.database.repositories import bulk_copy_dataframe, truncate_tables
from src.ingestion.load_customers import load_raw_customers, load_raw_riders
from src.ingestion.load_experiments import load_raw_experiments
from src.ingestion.load_orders import load_raw_orders
from src.ingestion.load_stores import load_hourly_rider_costs, load_raw_stores
from src.transformations.customer_metrics import build_customer_metrics
from src.transformations.experiment_metrics import build_experiment_results
from src.transformations.order_features import enrich_order_features
from src.transformations.profitability import (
    build_city_profitability,
    build_hourly_profitability,
    build_order_profitability,
    build_store_night_economics,
)
from src.utils.constants import IST_TIMEZONE, REQUIRED_RAW_FILES, STATUS_CANCELLED, STATUS_DELIVERED
from src.utils.helpers import build_spark_session, load_cost_sheet, validate_raw_files_present


def _write_parquet(df: DataFrame, output_dir: Path, name: str, logger: logging.Logger) -> None:
    """Write a Spark DataFrame to Parquet cleanly (atomic overwrite)."""
    target = output_dir / name
    df.write.mode("overwrite").parquet(str(target))
    logger.info("Wrote Parquet table: %s", target)


def run_etl(skip_db: bool = False) -> dict[str, int]:
    """Execute the full Bronze -> Silver -> Gold -> PostgreSQL pipeline."""
    settings: Settings = get_settings()
    logger = setup_logging(settings.log_level, settings.logs_dir / "etl_pipeline.log")
    batch_id = f"batch_{datetime.now(ZoneInfo(IST_TIMEZONE)).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    logger.info("Starting NIGHT OWL ETL pipeline | batch_id=%s", batch_id)

    validate_raw_files_present(settings.raw_data_dir, REQUIRED_RAW_FILES)
    cost_sheet = load_cost_sheet(settings.raw_data_dir)
    spark = build_spark_session(settings)
    audit_records: list[AuditRecord] = []

    try:
        # ------------------------------------------------------------------
        # STAGE 1: BRONZE INGESTION
        # ------------------------------------------------------------------
        raw_orders_df = load_raw_orders(spark, settings.raw_data_dir, batch_id)
        customers_df = load_raw_customers(spark, settings.raw_data_dir, batch_id)
        stores_df = load_raw_stores(spark, settings.raw_data_dir, batch_id)
        riders_df = load_raw_riders(spark, settings.raw_data_dir, batch_id)
        experiments_df = load_raw_experiments(spark, settings.raw_data_dir, batch_id)
        hourly_rider_costs_df = load_hourly_rider_costs(spark, settings.raw_data_dir)

        raw_orders_norm = convert_timestamps_to_ist(standardize_city(raw_orders_df))
        raw_orders_norm.cache()

        raw_orders_cnt = raw_orders_norm.count()
        raw_utc_cnt = raw_orders_norm.filter(F.col("is_utc_source")).count()
        audit_records.append(
            AuditRecord(
                batch_id=batch_id,
                stage_name="bronze_ingestion_orders",
                source_table="raw/orders.csv",
                original_row_count=raw_orders_cnt,
                processed_row_count=raw_orders_cnt,
                removed_row_count=0,
                removal_reason=f"Preserved raw orders (UTC source rows={raw_utc_cnt:,})",
                validation_result="PASS",
            )
        )

        # Validate experiment assignment integrity
        cust_cnt = customers_df.count()
        exp_cnt = experiments_df.count()
        exp_uniq_cnt = experiments_df.select("customer_id").distinct().count()
        missing_exp = customers_df.join(experiments_df, on="customer_id", how="left_anti").count()
        exp_groups = experiments_df.groupBy("experiment_group").count().collect()
        if exp_cnt != exp_uniq_cnt or len(exp_groups) < 2 or any(r["count"] == 0 for r in exp_groups):
            raise ValueError("Experiment assignment validation failed (duplicate users or empty group)")
        audit_records.append(
            AuditRecord(
                batch_id=batch_id,
                stage_name="dimension_experiment_validation",
                source_table="raw/experiment_assignment.csv",
                original_row_count=exp_cnt,
                processed_row_count=exp_uniq_cnt,
                removed_row_count=0,
                removal_reason=f"1:1 with customers={cust_cnt:,}, missing_exp={missing_exp}",
                validation_result="PASS" if missing_exp == 0 else "WARN",
            )
        )

        # ------------------------------------------------------------------
        # STAGE 2: SILVER CLEANING (DEDUP -> TEST EXCLUSION -> VALIDATION -> REFUNDS)
        # ------------------------------------------------------------------
        dedup_orders_df, dup_conflict_ex_df, dup_stats = deduplicate_orders(raw_orders_norm)
        dedup_orders_df.cache()

        audit_records.append(
            AuditRecord(
                batch_id=batch_id,
                stage_name="deduplication_orders",
                source_table="raw_orders",
                original_row_count=dup_stats.raw_row_count,
                processed_row_count=dup_stats.unique_order_id_count,
                removed_row_count=dup_stats.total_duplicates_removed,
                removal_reason=(
                    f"Removed {dup_stats.total_duplicates_removed:,} duplicate order_id rows: "
                    f"{dup_stats.exact_row_duplicates_removed:,} identical + "
                    f"{dup_stats.raw_conflicting_duplicates_removed:,} raw-conflicting "
                    f"(post-normalization business conflicts={dup_stats.post_norm_business_conflicts})"
                ),
                validation_result="PASS" if dup_stats.post_norm_business_conflicts == 0 else "WARN",
            )
        )

        test_orders_df = dedup_orders_df.filter(F.col("is_test") == F.lit(True))
        non_test_orders_df = dedup_orders_df.filter(F.col("is_test") == F.lit(False))
        test_unique_cnt = test_orders_df.count()
        non_test_cnt = non_test_orders_df.count()
        test_raw_cnt = raw_orders_norm.filter(F.col("is_test") == F.lit(True)).count()

        test_exceptions_df = test_orders_df.select(
            F.col("order_id").alias("record_id"),
            F.lit("QA_TEST_ORDER_EXCLUDED").alias("exception_type"),
            F.concat_ws("|", F.col("customer_id"), F.col("status"), F.col("gmv").cast("string")).alias(
                "details"
            ),
        )

        audit_records.append(
            AuditRecord(
                batch_id=batch_id,
                stage_name="test_order_exclusion",
                source_table="dedup_orders",
                original_row_count=dup_stats.unique_order_id_count,
                processed_row_count=non_test_cnt,
                removed_row_count=test_unique_cnt,
                removal_reason=(
                    f"Excluded is_test=TRUE QA transactions ({test_unique_cnt:,} unique / "
                    f"{test_raw_cnt:,} raw rows)"
                ),
                validation_result="PASS",
            )
        )

        valid_non_test_df, validation_exceptions_df = validate_orders_and_collect_exceptions(
            spark=spark,
            batch_id=batch_id,
            orders_df=non_test_orders_df,
            customers_df=customers_df,
            stores_df=stores_df,
            riders_df=riders_df,
            extra_exception_dfs=[dup_conflict_ex_df, test_exceptions_df],
        )

        clean_orders_base_df, linked_refunds_df, orphan_refund_ex_df = extract_and_link_refunds(
            valid_non_test_df
        )
        clean_orders_df = enrich_order_features(clean_orders_base_df)
        clean_orders_df.cache()
        linked_refunds_df.cache()

        now_ts = datetime.now(ZoneInfo(IST_TIMEZONE)).replace(tzinfo=None)
        orphan_refund_ex_full = orphan_refund_ex_df.withColumn("batch_id", F.lit(batch_id)).withColumn(
            "recorded_at_ist", F.lit(now_ts).cast("timestamp_ntz")
        ).select("batch_id", "record_id", "exception_type", "details", "recorded_at_ist")
        all_exceptions_df = validation_exceptions_df.unionByName(orphan_refund_ex_full)

        clean_cnt = clean_orders_df.count()
        delivered_cnt = clean_orders_df.filter(F.col("status") == F.lit(STATUS_DELIVERED)).count()
        cancelled_cnt = clean_orders_df.filter(F.col("status") == F.lit(STATUS_CANCELLED)).count()
        refund_cnt = linked_refunds_df.count()
        orphan_refund_cnt = orphan_refund_ex_df.count()

        audit_records.append(
            AuditRecord(
                batch_id=batch_id,
                stage_name="refund_linkage_and_separation",
                source_table="valid_non_test_orders",
                original_row_count=non_test_cnt,
                processed_row_count=clean_cnt,
                removed_row_count=refund_cnt,
                removal_reason=(
                    f"Separated {refund_cnt:,} unique REFUNDED rows into refunds table "
                    f"(orphan_refunds={orphan_refund_cnt}); remaining clean_orders={clean_cnt:,} "
                    f"(DELIVERED={delivered_cnt:,}, CANCELLED={cancelled_cnt:,})"
                ),
                validation_result="PASS" if orphan_refund_cnt == 0 else "WARN",
            )
        )

        # ------------------------------------------------------------------
        # STAGE 3: GOLD TRANSFORMATIONS
        # ------------------------------------------------------------------
        order_profitability_df = build_order_profitability(
            orders_enriched_df=clean_orders_df,
            refunds_df=linked_refunds_df,
            stores_df=stores_df,
            hourly_rider_costs_df=hourly_rider_costs_df,
            cost_sheet=cost_sheet,
        )
        order_profitability_df.cache()

        store_night_df = build_store_night_economics(
            spark=spark,
            order_profitability_df=order_profitability_df,
            stores_df=stores_df,
            cost_sheet=cost_sheet,
        )
        city_prof_df = build_city_profitability(order_profitability_df, store_night_df)
        hourly_prof_df = build_hourly_profitability(order_profitability_df, store_night_df)
        customer_metrics_df = build_customer_metrics(
            customers_df, experiments_df, order_profitability_df
        )
        experiment_results_df = build_experiment_results(customer_metrics_df)

        gold_order_cnt = order_profitability_df.count()
        store_night_cnt = store_night_df.count()
        audit_records.append(
            AuditRecord(
                batch_id=batch_id,
                stage_name="gold_analytical_layer",
                source_table="clean_orders",
                original_row_count=delivered_cnt,
                processed_row_count=gold_order_cnt,
                removed_row_count=0,
                removal_reason=(
                    f"Built order_profitability ({gold_order_cnt:,} delivered orders) & "
                    f"store_night_economics ({store_night_cnt:,} store-nights)"
                ),
                validation_result="PASS" if gold_order_cnt == delivered_cnt else "FAIL",
            )
        )

        audit_df = build_audit_dataframe(spark, audit_records)

        # Persist Silver & Gold Parquet datasets
        silver_tables = {
            "clean_orders": clean_orders_df.drop("ingestion_batch_id", "source_file", "ingested_at_ist", "raw_row_seq"),
            "refunds_clean": linked_refunds_df,
            "customers": customers_df.drop("ingestion_batch_id"),
            "stores": stores_df.drop("ingestion_batch_id"),
            "riders": riders_df.drop("ingestion_batch_id"),
            "experiment_assignment": experiments_df.drop("ingestion_batch_id"),
            "etl_audit_log": audit_df,
            "etl_exceptions": all_exceptions_df,
        }
        for name, sdf in silver_tables.items():
            _write_parquet(sdf, settings.processed_data_dir, name, logger)

        gold_tables = {
            "order_profitability": order_profitability_df.drop("ingestion_batch_id", "source_file", "ingested_at_ist", "raw_row_seq"),
            "store_night_economics": store_night_df,
            "city_profitability": city_prof_df,
            "hourly_profitability": hourly_prof_df,
            "customer_metrics": customer_metrics_df,
            "experiment_results": experiment_results_df,
        }
        for name, gdf in gold_tables.items():
            _write_parquet(gdf, settings.gold_data_dir, name, logger)

        # ------------------------------------------------------------------
        # STAGE 4: IDEMPOTENT POSTGRESQL LOAD
        # ------------------------------------------------------------------
        if not skip_db:
            ensure_database_exists(settings.db)
            engine = get_engine(settings.db)
            try:
                apply_sql_file(engine, settings.project_root / "src" / "database" / "schema.sql")

                truncate_tables(
                    engine,
                    [
                        "raw.raw_orders",
                        "staging.etl_audit_log",
                        "staging.etl_exceptions",
                        "analytics.order_profitability",
                        "analytics.store_night_economics",
                        "analytics.city_profitability",
                        "analytics.hourly_profitability",
                        "analytics.customer_metrics",
                        "analytics.experiment_results",
                        "analytics.refunds",
                        "analytics.clean_orders",
                        "analytics.experiment_assignments",
                        "analytics.customers",
                        "analytics.stores",
                        "analytics.riders",
                        "analytics.hourly_rider_costs",
                        "analytics.business_cost_config",
                    ],
                )

                # Load dimensions & config
                bulk_copy_dataframe(
                    engine,
                    customers_df.drop("ingestion_batch_id").toPandas(),
                    "analytics.customers",
                )
                bulk_copy_dataframe(
                    engine,
                    stores_df.drop("ingestion_batch_id").toPandas(),
                    "analytics.stores",
                )
                bulk_copy_dataframe(
                    engine,
                    riders_df.drop("ingestion_batch_id").toPandas(),
                    "analytics.riders",
                )
                bulk_copy_dataframe(
                    engine,
                    experiments_df.drop("ingestion_batch_id").toPandas(),
                    "analytics.experiment_assignments",
                )
                bulk_copy_dataframe(
                    engine,
                    hourly_rider_costs_df.toPandas(),
                    "analytics.hourly_rider_costs",
                )

                cost_cfg_pdf = pd.DataFrame(
                    [
                        {
                            "config_key": "gross_margin_on_goods",
                            "config_value": float(cost_sheet["gross_margin_on_goods"]),
                            "notes": cost_sheet.get("notes", ""),
                        },
                        {
                            "config_key": "packaging_cost_per_order",
                            "config_value": float(cost_sheet["packaging_cost_per_order"]),
                            "notes": "INR per delivered order",
                        },
                        {
                            "config_key": "night_store_cost_per_store_per_night_inr",
                            "config_value": float(
                                cost_sheet["night_store_cost_per_store_per_night_inr"]
                            ),
                            "notes": "Fixed cost per night-enabled store per night (00:00-04:00 IST)",
                        },
                    ]
                )
                bulk_copy_dataframe(engine, cost_cfg_pdf, "analytics.business_cost_config")

                # Load Bronze raw_orders (via Arrow->Pandas->COPY for speed & schema preservation)
                raw_pg_df = raw_orders_norm.select(
                    "raw_row_seq",
                    "order_id",
                    "customer_id",
                    "store_id",
                    "rider_id",
                    "city",
                    "created_at",
                    "source_system",
                    "status",
                    "gmv",
                    "discount",
                    "delivery_fee",
                    "promo_code",
                    "promised_minutes",
                    "delivered_minutes",
                    "is_test",
                    "is_utc_source",
                    "ingestion_batch_id",
                    "source_file",
                    F.col("ingested_at_ist").cast("timestamp_ntz").alias("ingested_at_ist"),
                ).toPandas()
                bulk_copy_dataframe(engine, raw_pg_df, "raw.raw_orders")

                # Load Staging audit & exceptions
                bulk_copy_dataframe(
                    engine,
                    audit_df.toPandas(),
                    "staging.etl_audit_log",
                )
                bulk_copy_dataframe(
                    engine,
                    all_exceptions_df.toPandas(),
                    "staging.etl_exceptions",
                )

                # Load Silver clean_orders & refunds
                clean_pg_pdf = clean_orders_df.select(
                    "order_id",
                    "customer_id",
                    "store_id",
                    "rider_id",
                    F.col("city").alias("city_raw"),
                    "city_clean",
                    "created_at_raw",
                    "created_at_ist",
                    "created_at_utc",
                    "is_utc_source",
                    "source_system",
                    "status",
                    "gmv",
                    "discount",
                    "delivery_fee",
                    "promo_code",
                    "promised_minutes",
                    F.col("delivered_minutes").cast("int").alias("delivered_minutes"),
                    "is_test",
                    "order_date_ist",
                    "hour_ist",
                    "is_night",
                    "day_part",
                    "since_launch",
                    F.col("week_number").cast("int").alias("week_number"),
                    "day_of_week",
                    "is_on_time",
                    "delivery_delay_minutes",
                ).toPandas()
                clean_pg_pdf["delivered_minutes"] = clean_pg_pdf["delivered_minutes"].astype("Int64")
                bulk_copy_dataframe(engine, clean_pg_pdf, "analytics.clean_orders")

                bulk_copy_dataframe(
                    engine,
                    linked_refunds_df.toPandas(),
                    "analytics.refunds",
                )

                # Load Gold tables
                order_prof_pdf = order_profitability_df.select(
                    "order_id",
                    "customer_id",
                    "store_id",
                    "rider_id",
                    "city_clean",
                    "created_at_ist",
                    "order_date_ist",
                    "hour_ist",
                    "is_night",
                    "day_part",
                    "since_launch",
                    F.col("week_number").cast("int").alias("week_number"),
                    "day_of_week",
                    "promo_code",
                    "promised_minutes",
                    F.col("delivered_minutes").cast("int").alias("delivered_minutes"),
                    "is_on_time",
                    "delivery_delay_minutes",
                    "night_enabled",
                    "gmv",
                    "discount",
                    "delivery_fee",
                    "refund_amount",
                    "is_refunded",
                    "net_gmv",
                    "net_goods_after_discount",
                    "gross_margin_revenue",
                    "net_revenue",
                    "rider_cost",
                    "packaging_cost",
                    "variable_contribution",
                    F.col("store_night_order_count").cast("int").alias("store_night_order_count"),
                    "allocated_night_store_cost",
                    "total_contribution",
                    "refund_adjusted_net_revenue",
                    "refund_adjusted_total_contribution",
                ).toPandas()
                order_prof_pdf["store_night_order_count"] = order_prof_pdf[
                    "store_night_order_count"
                ].astype("Int64")
                bulk_copy_dataframe(engine, order_prof_pdf, "analytics.order_profitability")

                bulk_copy_dataframe(
                    engine, store_night_df.toPandas(), "analytics.store_night_economics"
                )
                bulk_copy_dataframe(
                    engine, city_prof_df.toPandas(), "analytics.city_profitability"
                )
                bulk_copy_dataframe(
                    engine, hourly_prof_df.toPandas(), "analytics.hourly_profitability"
                )
                bulk_copy_dataframe(
                    engine, customer_metrics_df.toPandas(), "analytics.customer_metrics"
                )
                bulk_copy_dataframe(
                    engine, experiment_results_df.toPandas(), "analytics.experiment_results"
                )

                apply_sql_file(engine, settings.sql_dir / "04_reporting_views.sql")
            finally:
                engine.dispose()
        else:
            logger.warning("Skipped PostgreSQL load (--skip-db specified).")

        summary = {
            "raw_orders": raw_orders_cnt,
            "raw_utc_rows": raw_utc_cnt,
            "duplicates_removed": dup_stats.total_duplicates_removed,
            "test_orders_removed": test_unique_cnt,
            "clean_orders": clean_cnt,
            "clean_delivered_orders": delivered_cnt,
            "clean_cancelled_orders": cancelled_cnt,
            "clean_refunds": refund_cnt,
            "store_nights": store_night_cnt,
        }
        logger.info("ETL Pipeline completed successfully: %s", summary)
        return summary
    finally:
        spark.stop()


def main() -> int:
    parser = argparse.ArgumentParser(description="Run NIGHT OWL ETL pipeline")
    parser.add_argument(
        "--skip-db",
        action="store_true",
        help="Run PySpark Bronze/Silver/Gold stages without loading PostgreSQL",
    )
    args = parser.parse_args()
    run_etl(skip_db=args.skip_db)
    return 0


if __name__ == "__main__":
    sys.exit(main())
