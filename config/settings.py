"""Centralized configuration for NIGHT OWL."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import load_dotenv

PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")


@dataclass(frozen=True)
class DatabaseConfig:
    """PostgreSQL connection settings."""

    host: str
    port: int
    database: str
    user: str
    password: str
    admin_db: str = "postgres"

    @property
    def sqlalchemy_url(self) -> str:
        """Build a SQLAlchemy 2.0 + psycopg3 connection URL."""
        pwd = quote_plus(self.password)
        return f"postgresql+psycopg://{self.user}:{pwd}@{self.host}:{self.port}/{self.database}"

    @property
    def admin_sqlalchemy_url(self) -> str:
        """Build a SQLAlchemy URL targeting the administrative database."""
        pwd = quote_plus(self.password)
        return f"postgresql+psycopg://{self.user}:{pwd}@{self.host}:{self.port}/{self.admin_db}"

    @property
    def jdbc_url(self) -> str:
        """Build a PostgreSQL JDBC connection string for PySpark."""
        return f"jdbc:postgresql://{self.host}:{self.port}/{self.database}"


@dataclass(frozen=True)
class SparkConfig:
    """Local PySpark execution settings for Windows 11."""

    app_name: str
    master: str
    driver_memory: str
    java_home: str
    hadoop_home: str
    postgres_jdbc_jar: Path
    timezone: str = "Asia/Kolkata"


@dataclass(frozen=True)
class Settings:
    """Top-level project paths and service configurations."""

    project_root: Path
    raw_data_dir: Path
    processed_data_dir: Path
    gold_data_dir: Path
    reports_dir: Path
    logs_dir: Path
    sql_dir: Path
    db: DatabaseConfig
    spark: SparkConfig
    log_level: str
    enable_ai_narrative: bool
    openai_api_key: str
    openai_model: str


def get_settings() -> Settings:
    """Load validated settings from environment variables and defaults."""
    jdbc_rel = os.getenv("POSTGRES_JDBC_JAR", "jars/postgresql-42.7.15.jar")
    jdbc_path = Path(jdbc_rel)
    if not jdbc_path.is_absolute():
        jdbc_path = PROJECT_ROOT / jdbc_path

    db_cfg = DatabaseConfig(
        host=os.getenv("PG_HOST", "localhost"),
        port=int(os.getenv("PG_PORT", "5432")),
        database=os.getenv("PG_DATABASE", "zippto_night_owl"),
        user=os.getenv("PG_USER", "postgres"),
        password=os.getenv("PG_PASSWORD", ""),
        admin_db=os.getenv("PG_ADMIN_DB", "postgres"),
    )

    spark_cfg = SparkConfig(
        app_name="ZipptoNightOwlETL",
        master=os.getenv("SPARK_MASTER", "local[*]"),
        driver_memory=os.getenv("SPARK_DRIVER_MEMORY", "4g"),
        java_home=os.getenv("JAVA_HOME", ""),
        hadoop_home=os.getenv("HADOOP_HOME", ""),
        postgres_jdbc_jar=jdbc_path,
    )

    return Settings(
        project_root=PROJECT_ROOT,
        raw_data_dir=PROJECT_ROOT / "data" / "raw",
        processed_data_dir=PROJECT_ROOT / "data" / "processed",
        gold_data_dir=PROJECT_ROOT / "data" / "gold",
        reports_dir=PROJECT_ROOT / "reports",
        logs_dir=PROJECT_ROOT / "logs",
        sql_dir=PROJECT_ROOT / "sql",
        db=db_cfg,
        spark=spark_cfg,
        log_level=os.getenv("LOG_LEVEL", "INFO"),
        enable_ai_narrative=os.getenv("ENABLE_AI_NARRATIVE", "false").lower() == "true",
        openai_api_key=os.getenv("OPENAI_API_KEY", ""),
        openai_model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
    )
