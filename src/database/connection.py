"""PostgreSQL engine, connection validation, database provisioning, and schema initialization."""

from __future__ import annotations

import logging
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from config.settings import DatabaseConfig

logger = logging.getLogger("night_owl.database")


def get_engine(db_cfg: DatabaseConfig, admin: bool = False) -> Engine:
    """Create a SQLAlchemy 2.0 Engine using psycopg3."""
    if not db_cfg.password:
        raise ValueError(
            "PG_PASSWORD is not set. Configure .env with valid PostgreSQL credentials before connecting."
        )
    url = db_cfg.admin_sqlalchemy_url if admin else db_cfg.sqlalchemy_url
    return create_engine(url, pool_pre_ping=True, future=True)


def ensure_database_exists(db_cfg: DatabaseConfig) -> None:
    """Create the target PostgreSQL database if it does not yet exist."""
    admin_engine = get_engine(db_cfg, admin=True)
    try:
        with admin_engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            exists = conn.execute(
                text("SELECT 1 FROM pg_database WHERE datname = :dbname"),
                {"dbname": db_cfg.database},
            ).scalar()
            if not exists:
                # Database identifiers cannot be bound parameters; validate safe characters first
                safe_name = db_cfg.database
                if not safe_name.replace("_", "").isalnum():
                    raise ValueError(f"Unsafe database name: {safe_name}")
                conn.execute(text(f'CREATE DATABASE "{safe_name}"'))
                logger.info("Created PostgreSQL database '%s'", safe_name)
            else:
                logger.info("PostgreSQL database '%s' already exists", db_cfg.database)
    finally:
        admin_engine.dispose()


def apply_sql_file(engine: Engine, sql_path: Path) -> None:
    """Execute a multi-statement SQL script inside a transaction."""
    if not sql_path.exists():
        raise FileNotFoundError(f"SQL script not found: {sql_path}")
    sql_text = sql_path.read_text(encoding="utf-8")
    try:
        with engine.begin() as conn:
            raw_conn = conn.connection.driver_connection
            with raw_conn.cursor() as cur:
                cur.execute(sql_text)
                while cur.nextset():
                    pass
        logger.info("Applied SQL script: %s", sql_path.name)
    except SQLAlchemyError as exc:
        logger.error("Failed executing SQL script %s: %s", sql_path, exc)
        raise


def test_connection(db_cfg: DatabaseConfig) -> bool:
    """Verify PostgreSQL connectivity cleanly for UI/CLI diagnostics."""
    engine = get_engine(db_cfg)
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception as exc:
        logger.error("PostgreSQL connection check failed: %s", exc)
        return False
    finally:
        engine.dispose()
