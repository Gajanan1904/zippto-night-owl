"""Reproducible PostgreSQL -> Neon schema & data migration and parity verifier."""

from __future__ import annotations

import argparse
import os
import socket
import sys
import time
from pathlib import Path
from typing import Any

import psycopg
from dotenv import dotenv_values
from sqlalchemy import create_engine

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config.settings import get_settings, normalize_database_url  # noqa: E402
from src.analytics.mandatory_questions import compute_mandatory_questions_from_db  # noqa: E402
from src.database.connection import apply_sql_file, get_engine  # noqa: E402

# Parent-first topological table order preserving all FK constraints
MIGRATION_TABLES: tuple[str, ...] = (
    # Tier 0: Independent tables (dimensions, config, staging, Bronze, pre-aggregates)
    "analytics.stores",
    "analytics.riders",
    "analytics.hourly_rider_costs",
    "analytics.business_cost_config",
    "analytics.city_profitability",
    "analytics.hourly_profitability",
    "analytics.experiment_results",
    "staging.etl_audit_log",
    "staging.etl_exceptions",
    "analytics.customers",
    "raw.raw_orders",
    # Tier 1: Child tables depending on Tier 0
    "analytics.experiment_assignments",
    "analytics.store_night_economics",
    "analytics.customer_metrics",
    "analytics.clean_orders",
    # Tier 2: Child tables depending on Tier 1
    "analytics.refunds",
    "analytics.order_profitability",
)

# Primary key columns for deterministic keyset batching on large tables
KEYSET_BATCH_TABLES: dict[str, tuple[str, int]] = {
    "raw.raw_orders": ("raw_row_seq", 50_000),
    "analytics.clean_orders": ("order_id", 50_000),
    "analytics.order_profitability": ("order_id", 50_000),
}

EXPECTED_REPORTING_VIEWS: tuple[str, ...] = (
    "v_city_performance",
    "v_customer_cohort_summary",
    "v_daily_night_vs_day_trends",
    "v_executive_kpis",
    "v_experiment_itt",
    "v_hourly_night_operations",
    "v_store_night_utilization",
    "v_unit_economics_waterfall",
)


def _build_psycopg_conninfo_from_env(env_path: Path | None = None, env_var: str = "") -> str:
    """Construct a PostgreSQL libpq/psycopg3 URI without printing credentials."""
    if env_var:
        raw_url = os.getenv(env_var, "").strip()
        if raw_url:
            norm = normalize_database_url(raw_url)
            return norm.replace("postgresql+psycopg://", "postgresql://", 1)

    if env_path is None:
        raise ValueError("Provide either source URL env var or --source-env file path.")
    if not env_path.exists():
        raise FileNotFoundError(f"Source .env file not found: {env_path}")

    vals = dotenv_values(env_path)
    if vals.get("DATABASE_URL"):
        norm = normalize_database_url(str(vals["DATABASE_URL"]))
        return norm.replace("postgresql+psycopg://", "postgresql://", 1)

    host = vals.get("PG_HOST", "localhost")
    port = vals.get("PG_PORT", "5432")
    db = vals.get("PG_DATABASE", "zippto_night_owl")
    user = vals.get("PG_USER", "postgres")
    pwd = vals.get("PG_PASSWORD", "")
    sslmode = vals.get("PG_SSLMODE", "")
    if not pwd:
        raise ValueError("Source credentials missing password.")
    from urllib.parse import quote_plus

    base = f"postgresql://{user}:{quote_plus(pwd)}@{host}:{port}/{db}"
    return f"{base}?sslmode={sslmode}" if sslmode else base


def _resolve_ipv4(host: str, port: int) -> str | None:
    """Resolve IPv4 address explicitly to avoid Windows IPv6 stall/timeout."""
    if not host:
        return None
    for attempt in range(4):
        try:
            return socket.getaddrinfo(host, port, socket.AF_INET, socket.SOCK_STREAM)[0][4][0]
        except OSError:
            if attempt == 3:
                return None
            time.sleep(1.5 * (attempt + 1))
    return None


def _connect_target(conninfo: str, hostaddr: str | None) -> psycopg.Connection:
    """Open target Neon connection using explicit IPv4 when resolved."""
    kwargs: dict[str, Any] = {"connect_timeout": 30}
    if hostaddr:
        kwargs["hostaddr"] = hostaddr
    return psycopg.connect(conninfo, **kwargs)


def _get_table_columns(conn: psycopg.Connection, qualified_table: str) -> list[str]:
    schema, table = qualified_table.split(".", 1)
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT column_name
            FROM information_schema.columns
            WHERE table_schema = %s AND table_name = %s
            ORDER BY ordinal_position
            """,
            (schema, table),
        )
        return [row[0] for row in cur.fetchall()]


def _count_rows(conn: psycopg.Connection, qualified_table: str) -> int:
    schema, table = qualified_table.split(".", 1)
    with conn.cursor() as cur:
        cur.execute(f'SELECT COUNT(*) FROM "{schema}"."{table}"')
        row = cur.fetchone()
        return int(row[0]) if row else 0


def _sync_serial_sequence(conn: psycopg.Connection, qualified_table: str, pk_col: str) -> None:
    schema, table = qualified_table.split(".", 1)
    with conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT setval(
                pg_get_serial_sequence(%s, %s),
                COALESCE((SELECT MAX("{pk_col}") FROM "{schema}"."{table}"), 1),
                COALESCE((SELECT MAX("{pk_col}") IS NOT NULL FROM "{schema}"."{table}"), false)
            )
            """,
            (qualified_table, pk_col),
        )


def _upload_binary_buffer(
    target_pg_conninfo: str,
    host: str,
    port: int,
    schema: str,
    table: str,
    col_sql: str,
    payload: bytearray,
    retries: int = 4,
) -> float:
    """Upload a buffered binary COPY stream to Neon with transient network retries."""
    last_err: Exception | None = None
    for attempt in range(retries):
        hostaddr = _resolve_ipv4(host, port)
        try:
            with _connect_target(target_pg_conninfo, hostaddr) as dst_conn:
                t0 = time.perf_counter()
                with dst_conn.cursor() as dc:
                    dc.execute("SET LOCAL statement_timeout = 0")
                    with dc.copy(
                        f'COPY "{schema}"."{table}" ({col_sql}) FROM STDIN (FORMAT BINARY)'
                    ) as copy_in:
                        mv = memoryview(payload)
                        for off in range(0, len(payload), 1048576):
                            copy_in.write(mv[off : off + 1048576])
                dst_conn.commit()
                return time.perf_counter() - t0
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            if attempt < retries - 1:
                wait_s = 2 * (attempt + 1)
                print(
                    f"    Transient error uploading {schema}.{table} ({type(exc).__name__}); retrying in {wait_s}s...",
                    flush=True,
                )
                time.sleep(wait_s)
    raise RuntimeError(f"Failed uploading batch to {schema}.{table}: {type(last_err).__name__}")


def _migrate_single_table_full(
    src_conn: psycopg.Connection,
    target_pg_conninfo: str,
    host: str,
    port: int,
    qualified_table: str,
) -> None:
    schema, table = qualified_table.split(".", 1)
    cols = _get_table_columns(src_conn, qualified_table)
    col_sql = ", ".join(f'"{c}"' for c in cols)
    buf = bytearray()
    with src_conn.cursor() as sc:
        with sc.copy(f'COPY "{schema}"."{table}" ({col_sql}) TO STDOUT (FORMAT BINARY)') as copy_out:
            for chunk in copy_out:
                buf.extend(chunk)
    dt = _upload_binary_buffer(target_pg_conninfo, host, port, schema, table, col_sql, buf)
    mb = len(buf) / 1048576.0
    print(f"  Migrated {qualified_table}: {mb:.2f} MB ({dt:.2f}s)", flush=True)


def _migrate_table_keyset_batches(
    src_conn: psycopg.Connection,
    target_pg_conninfo: str,
    host: str,
    port: int,
    qualified_table: str,
    pk_col: str,
    batch_size: int,
    total_expected: int,
) -> None:
    schema, table = qualified_table.split(".", 1)
    cols = _get_table_columns(src_conn, qualified_table)
    col_sql = ", ".join(f'"{c}"' for c in cols)
    last_pk: Any = None
    loaded = 0
    batch_num = 0

    while True:
        batch_num += 1
        with src_conn.cursor() as sc:
            if last_pk is None:
                bound_sql = (
                    f'SELECT MAX("{pk_col}"), COUNT(*) FROM ('
                    f'SELECT "{pk_col}" FROM "{schema}"."{table}" ORDER BY "{pk_col}" ASC LIMIT {batch_size}'
                    f") sub"
                )
                row = sc.execute(bound_sql).fetchone()
                end_pk, batch_rows = row[0], int(row[1])
                if batch_rows == 0:
                    break
                where_clause = f'"{pk_col}" <= %s'
                params: tuple[Any, ...] = (end_pk,)
            else:
                bound_sql = (
                    f'SELECT MAX("{pk_col}"), COUNT(*) FROM ('
                    f'SELECT "{pk_col}" FROM "{schema}"."{table}" '
                    f'WHERE "{pk_col}" > %s ORDER BY "{pk_col}" ASC LIMIT {batch_size}'
                    f") sub"
                )
                row = sc.execute(bound_sql, (last_pk,)).fetchone()
                end_pk, batch_rows = row[0], int(row[1])
                if batch_rows == 0:
                    break
                where_clause = f'"{pk_col}" > %s AND "{pk_col}" <= %s'
                params = (last_pk, end_pk)

            # Build inline literal safely (int or single-quoted alphanumeric ID)
            if isinstance(end_pk, int):
                cond = (
                    f'"{pk_col}" <= {end_pk}'
                    if last_pk is None
                    else f'"{pk_col}" > {last_pk} AND "{pk_col}" <= {end_pk}'
                )
            else:
                safe_end = str(end_pk).replace("'", "''")
                if last_pk is None:
                    cond = f'"{pk_col}" <= \'{safe_end}\''
                else:
                    safe_last = str(last_pk).replace("'", "''")
                    cond = f'"{pk_col}" > \'{safe_last}\' AND "{pk_col}" <= \'{safe_end}\''

            buf = bytearray()
            copy_query = (
                f'COPY (SELECT {col_sql} FROM "{schema}"."{table}" WHERE {cond} ORDER BY "{pk_col}" ASC) '
                f"TO STDOUT (FORMAT BINARY)"
            )
            with sc.copy(copy_query) as copy_out:
                for chunk in copy_out:
                    buf.extend(chunk)

        dt = _upload_binary_buffer(target_pg_conninfo, host, port, schema, table, col_sql, buf)
        loaded += batch_rows
        last_pk = end_pk
        mb = len(buf) / 1048576.0
        rate = mb / max(dt, 0.01)
        print(
            f"  {qualified_table} batch {batch_num}: +{batch_rows:,} rows ({loaded:,}/{total_expected:,}, {mb:.2f} MB in {dt:.1f}s @ {rate:.2f} MB/s)",
            flush=True,
        )


def migrate_to_neon(source_conninfo: str, dry_run: bool = False) -> int:
    """Reproducibly migrate schemas, tables, constraints, data, and views from source PG to Neon."""
    settings = get_settings()
    if not settings.db.is_configured:
        raise ValueError("Target Neon DATABASE_URL / PG_PASSWORD not configured in deployment .env")

    target_sa_url = settings.db.sqlalchemy_url
    target_pg_conninfo = target_sa_url.replace("postgresql+psycopg://", "postgresql://", 1)

    with psycopg.connect(source_conninfo, connect_timeout=15) as src_conn:
        src_counts = {tbl: _count_rows(src_conn, tbl) for tbl in MIGRATION_TABLES}
        print("=== SOURCE TABLE COUNTS ===", flush=True)
        for tbl, cnt in src_counts.items():
            print(f"  {tbl}: {cnt:,}", flush=True)

        if dry_run:
            print("Dry run complete; no changes written to Neon.", flush=True)
            return 0

    # 1. Apply DDL schema cleanly via SQLAlchemy engine
    dst_engine = get_engine(settings.db)
    try:
        schema_sql = settings.project_root / "src" / "database" / "schema.sql"
        views_sql = settings.sql_dir / "04_reporting_views.sql"
        apply_sql_file(dst_engine, schema_sql)
        print("Applied schema.sql to Neon cleanly.", flush=True)

        # 2. Truncate target tables atomically for idempotent reload
        hostaddr = _resolve_ipv4(settings.db.host, settings.db.port)
        with _connect_target(target_pg_conninfo, hostaddr) as dst_conn:
            with dst_conn.cursor() as cur:
                cur.execute("SET LOCAL statement_timeout = 0")
                reverse_list = ", ".join(reversed(MIGRATION_TABLES))
                cur.execute(f"TRUNCATE TABLE {reverse_list} RESTART IDENTITY CASCADE")
            dst_conn.commit()
        print("Truncated target Neon tables for idempotent migration.", flush=True)

        # 3. Migrate tables cleanly in topological FK order
        with psycopg.connect(source_conninfo, connect_timeout=30) as src_conn:
            for tbl in MIGRATION_TABLES:
                if tbl in KEYSET_BATCH_TABLES:
                    pk_col, b_size = KEYSET_BATCH_TABLES[tbl]
                    _migrate_table_keyset_batches(
                        src_conn,
                        target_pg_conninfo,
                        settings.db.host,
                        settings.db.port,
                        tbl,
                        pk_col,
                        b_size,
                        src_counts[tbl],
                    )
                else:
                    _migrate_single_table_full(
                        src_conn,
                        target_pg_conninfo,
                        settings.db.host,
                        settings.db.port,
                        tbl,
                    )

        # Synchronize SERIAL sequences on staging audit/exceptions tables
        hostaddr = _resolve_ipv4(settings.db.host, settings.db.port)
        with _connect_target(target_pg_conninfo, hostaddr) as dst_conn:
            _sync_serial_sequence(dst_conn, "staging.etl_audit_log", "audit_id")
            _sync_serial_sequence(dst_conn, "staging.etl_exceptions", "exception_id")
            dst_conn.commit()

        # 4. Recreate all 8 reporting views on Neon
        apply_sql_file(dst_engine, views_sql)
        print("Applied 04_reporting_views.sql to Neon cleanly.", flush=True)

        # 5. Reconcile table row counts, view counts, DB size, and 12 mandatory metrics
        hostaddr = _resolve_ipv4(settings.db.host, settings.db.port)
        mismatches: list[str] = []
        with _connect_target(target_pg_conninfo, hostaddr) as dst_conn:
            print("\n=== ROW COUNT RECONCILIATION (LOCAL PG vs NEON) ===", flush=True)
            for tbl in MIGRATION_TABLES:
                dcnt = _count_rows(dst_conn, tbl)
                scnt = src_counts[tbl]
                ok = "MATCH" if dcnt == scnt else "MISMATCH"
                if dcnt != scnt:
                    mismatches.append(f"{tbl}: source={scnt} vs neon={dcnt}")
                print(f"  [{ok}] {tbl}: source={scnt:,} | neon={dcnt:,}", flush=True)

            with dst_conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT table_name
                    FROM information_schema.views
                    WHERE table_schema = 'reporting'
                    ORDER BY table_name
                    """
                )
                neon_views = tuple(r[0] for r in cur.fetchall())
                cur.execute("SELECT ROUND(pg_database_size(current_database()) / 1048576.0, 2)")
                neon_db_mb = cur.fetchone()[0]
            print(f"\nReporting views in Neon ({len(neon_views)}): {neon_views}", flush=True)
            print(f"Neon database size after migration: {neon_db_mb} MB", flush=True)

        if neon_views != EXPECTED_REPORTING_VIEWS:
            raise RuntimeError(f"Reporting views mismatch: {neon_views} != {EXPECTED_REPORTING_VIEWS}")
        if mismatches:
            raise RuntimeError(f"Row count mismatches: {mismatches}")

        # 6. Run mandatory 12 business questions directly against Neon vs local PG
        src_sa_url = source_conninfo.replace("postgresql://", "postgresql+psycopg://", 1)
        src_engine = create_engine(src_sa_url, future=True)
        try:
            local_mq = compute_mandatory_questions_from_db(src_engine)
            neon_mq = compute_mandatory_questions_from_db(dst_engine)
            print("\n=== 12 MANDATORY BUSINESS QUESTIONS RECONCILIATION (LOCAL PG vs NEON) ===", flush=True)
            for lq, nq in zip(local_mq, neon_mq):
                matched = lq.result_summary == nq.result_summary
                status = "MATCH" if matched else "MISMATCH"
                print(f"  [{status}] {nq.question_id}: {nq.result_summary}", flush=True)
                if not matched:
                    mismatches.append(f"{nq.question_id}: local='{lq.result_summary}' vs neon='{nq.result_summary}'")

            if mismatches:
                raise RuntimeError(f"Business metric mismatches: {mismatches}")
        finally:
            src_engine.dispose()

        print("\nALL MIGRATION & RECONCILIATION CHECKS PASSED!", flush=True)
        return 0
    finally:
        dst_engine.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(description="Migrate verified local PostgreSQL warehouse to Neon.")
    parser.add_argument(
        "--source-env",
        type=Path,
        default=None,
        help="Path to local PostgreSQL .env file (read-only source).",
    )
    parser.add_argument(
        "--source-url-env",
        type=str,
        default="SOURCE_DATABASE_URL",
        help="Environment variable name holding source PostgreSQL URL (alternative to --source-env).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Inspect source row counts without modifying Neon.",
    )
    args = parser.parse_args()
    src_conninfo = _build_psycopg_conninfo_from_env(env_path=args.source_env, env_var=args.source_url_env)
    return migrate_to_neon(src_conninfo, dry_run=args.dry_run)


if __name__ == "__main__":
    raise SystemExit(main())
