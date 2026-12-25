"""Idempotent PostgreSQL bulk persistence and analytical query repositories."""

from __future__ import annotations

import io
import logging
from typing import TYPE_CHECKING, Iterable

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

if TYPE_CHECKING:
    from pyspark.sql import DataFrame

logger = logging.getLogger("night_owl.repositories")


def truncate_tables(engine: Engine, qualified_tables: Iterable[str]) -> None:
    """Truncate target tables atomically inside a single transaction for idempotent loads."""
    table_list = ", ".join(qualified_tables)
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE TABLE {table_list} RESTART IDENTITY CASCADE"))
    logger.info("Truncated tables: %s", table_list)


def bulk_copy_dataframe(engine: Engine, df: pd.DataFrame, qualified_table: str) -> int:
    """Stream a Pandas DataFrame into PostgreSQL via psycopg3 COPY FROM STDIN inside a transaction."""
    if df.empty:
        return 0

    columns = list(df.columns)
    col_sql = ", ".join(f'"{c}"' for c in columns)
    buffer = io.StringIO()
    df.to_csv(buffer, index=False, header=False, na_rep="\\N")
    buffer.seek(0)

    copy_sql = f"COPY {qualified_table} ({col_sql}) FROM STDIN WITH (FORMAT CSV, NULL '\\N')"
    with engine.begin() as conn:
        raw_conn = conn.connection.driver_connection
        with raw_conn.cursor() as cur:
            with cur.copy(copy_sql) as copy:
                while chunk := buffer.read(65536):
                    copy.write(chunk)
    row_count = len(df)
    logger.info("Bulk loaded %s rows into %s", f"{row_count:,}", qualified_table)
    return row_count


def spark_jdbc_append(
    spark_df: DataFrame,
    jdbc_url: str,
    user: str,
    password: str,
    qualified_table: str,
    batch_size: int = 10000,
) -> None:
    """Write a Spark DataFrame directly to an existing PostgreSQL table via JDBC."""
    (
        spark_df.write.format("jdbc")
        .option("url", jdbc_url)
        .option("dbtable", qualified_table)
        .option("user", user)
        .option("password", password)
        .option("driver", "org.postgresql.Driver")
        .option("batchsize", str(batch_size))
        .option("stringtype", "unspecified")
        .mode("append")
        .save()
    )
    logger.info("Spark JDBC appended rows into %s", qualified_table)


def query_dataframe(engine: Engine, sql: str, params: dict | None = None) -> pd.DataFrame:
    """Execute a parameterized read-only SQL query and return a Pandas DataFrame."""
    with engine.connect() as conn:
        return pd.read_sql_query(text(sql), conn, params=params or {})
