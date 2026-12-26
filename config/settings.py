"""Centralized configuration for NIGHT OWL."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import load_dotenv
from sqlalchemy.engine import make_url

PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")


def _read_streamlit_secret(key: str) -> str:
    """Safely look up a configuration key from Streamlit secrets without failing CLI/ETL runs."""
    secrets_files = (
        PROJECT_ROOT / ".streamlit" / "secrets.toml",
        Path.home() / ".streamlit" / "secrets.toml",
    )
    try:
        import streamlit as st

        runtime_active = bool(getattr(st, "runtime", None) and st.runtime.exists())
        if not runtime_active and not any(p.exists() for p in secrets_files):
            return ""
        secrets = getattr(st, "secrets", None)
        if secrets is None:
            return ""
        if key in secrets:
            val = secrets[key]
            return str(val).strip() if val is not None else ""
        for section in ("database", "postgres", "postgresql", "neon", "ai", "gemini", "groq", "openai"):
            if section in secrets:
                sub = secrets[section]
                if key in sub:
                    return str(sub[key]).strip()
                if key == "DATABASE_URL" and "url" in sub:
                    return str(sub["url"]).strip()
    except Exception:
        return ""
    return ""


def _get_config_value(key: str, default: str = "") -> str:
    """Resolve configuration from env / .env first, falling back to Streamlit Cloud secrets."""
    env_val = os.getenv(key)
    if env_val is not None and env_val.strip() != "":
        return env_val.strip()
    secret_val = _read_streamlit_secret(key)
    if secret_val:
        return secret_val
    return default


def normalize_database_url(raw_url: str) -> str:
    """Normalize a PostgreSQL / Neon connection string for SQLAlchemy 2.0 + psycopg3."""
    cleaned = raw_url.strip()
    if cleaned.lower().startswith("psql "):
        cleaned = cleaned[5:].strip()
    cleaned = cleaned.strip("'\"")
    if not cleaned:
        return ""
    url_obj = make_url(cleaned)
    if url_obj.drivername in ("postgres", "postgresql"):
        url_obj = url_obj.set(drivername="postgresql+psycopg")
    query = dict(url_obj.query)
    if url_obj.host and "neon.tech" in url_obj.host and "sslmode" not in query:
        query["sslmode"] = "require"
        url_obj = url_obj.set(query=query)
    return url_obj.render_as_string(hide_password=False)


@dataclass(frozen=True)
class DatabaseConfig:
    """PostgreSQL connection settings."""

    host: str
    port: int
    database: str
    user: str
    password: str
    admin_db: str = "postgres"
    database_url: str = ""
    sslmode: str = ""

    @property
    def is_configured(self) -> bool:
        """Whether a full connection URL or DB password is configured."""
        return bool(self.database_url or self.password)

    @property
    def sqlalchemy_url(self) -> str:
        """Build a SQLAlchemy 2.0 + psycopg3 connection URL."""
        if self.database_url:
            return self.database_url
        pwd = quote_plus(self.password)
        base = f"postgresql+psycopg://{self.user}:{pwd}@{self.host}:{self.port}/{self.database}"
        return f"{base}?sslmode={self.sslmode}" if self.sslmode else base

    @property
    def admin_sqlalchemy_url(self) -> str:
        """Build a SQLAlchemy URL targeting the administrative database."""
        if self.database_url:
            return make_url(self.database_url).set(database=self.admin_db).render_as_string(
                hide_password=False
            )
        pwd = quote_plus(self.password)
        base = f"postgresql+psycopg://{self.user}:{pwd}@{self.host}:{self.port}/{self.admin_db}"
        return f"{base}?sslmode={self.sslmode}" if self.sslmode else base

    @property
    def jdbc_url(self) -> str:
        """Build a PostgreSQL JDBC connection string for PySpark."""
        base = f"jdbc:postgresql://{self.host}:{self.port}/{self.database}"
        return f"{base}?sslmode={self.sslmode}" if self.sslmode else base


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
    enable_ai_analyst: bool = True
    ai_provider: str = "gemini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-helium"
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    groq_timeout_seconds: int = 60


def get_settings() -> Settings:
    """Load validated settings from environment variables, .env, or Streamlit secrets."""
    jdbc_rel = _get_config_value("POSTGRES_JDBC_JAR", "jars/postgresql-42.7.15.jar")
    jdbc_path = Path(jdbc_rel)
    if not jdbc_path.is_absolute():
        jdbc_path = PROJECT_ROOT / jdbc_path

    raw_db_url = normalize_database_url(_get_config_value("DATABASE_URL", ""))
    if raw_db_url:
        parsed_url = make_url(raw_db_url)
        db_cfg = DatabaseConfig(
            host=parsed_url.host or "",
            port=int(parsed_url.port or 5432),
            database=parsed_url.database or "neondb",
            user=parsed_url.username or "",
            password=parsed_url.password or "",
            admin_db=_get_config_value("PG_ADMIN_DB", "postgres"),
            database_url=raw_db_url,
            sslmode=str(parsed_url.query.get("sslmode", "")),
        )
    else:
        db_cfg = DatabaseConfig(
            host=_get_config_value("PG_HOST", "localhost"),
            port=int(_get_config_value("PG_PORT", "5432")),
            database=_get_config_value("PG_DATABASE", "zippto_night_owl"),
            user=_get_config_value("PG_USER", "postgres"),
            password=_get_config_value("PG_PASSWORD", ""),
            admin_db=_get_config_value("PG_ADMIN_DB", "postgres"),
            sslmode=_get_config_value("PG_SSLMODE", ""),
        )

    spark_cfg = SparkConfig(
        app_name="ZipptoNightOwlETL",
        master=_get_config_value("SPARK_MASTER", "local[*]"),
        driver_memory=_get_config_value("SPARK_DRIVER_MEMORY", "4g"),
        java_home=_get_config_value("JAVA_HOME", ""),
        hadoop_home=_get_config_value("HADOOP_HOME", ""),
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
        log_level=_get_config_value("LOG_LEVEL", "INFO"),
        enable_ai_narrative=_get_config_value("ENABLE_AI_NARRATIVE", "false").lower() == "true",
        openai_api_key=_get_config_value("OPENAI_API_KEY", ""),
        openai_model=_get_config_value("OPENAI_MODEL", "gpt-4o-mini"),
        enable_ai_analyst=_get_config_value("ENABLE_AI_ANALYST", "true").lower() == "true",
        ai_provider=(_get_config_value("AI_PROVIDER", "gemini").strip().lower() or "gemini"),
        gemini_api_key=_get_config_value("GEMINI_API_KEY", ""),
        gemini_model=(_get_config_value("GEMINI_MODEL", "gemini-helium").strip() or "gemini-helium"),
        groq_api_key=_get_config_value("GROQ_API_KEY", ""),
        groq_model=(_get_config_value("GROQ_MODEL", "openai/gpt-oss-120b").strip() or "openai/gpt-oss-120b"),
        groq_timeout_seconds=max(10, min(300, int(_get_config_value("GROQ_TIMEOUT_SECONDS", "60") or "60"))),
    )
