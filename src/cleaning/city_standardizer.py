"""Controlled city name standardization for orders and dimensions."""

from __future__ import annotations

from pyspark.sql import DataFrame
from pyspark.sql import functions as F

from src.utils.constants import CITY_STANDARDIZATION_MAP


def standardize_city(df: DataFrame, city_col: str = "city", out_col: str = "city_clean") -> DataFrame:
    """Trim whitespace, case-fold, and map raw city variants to canonical city names."""
    mapping_expr = F.create_map(
        *[item for pair in CITY_STANDARDIZATION_MAP.items() for item in (F.lit(pair[0]), F.lit(pair[1]))]
    )
    normalized_key = F.lower(F.trim(F.col(city_col)))
    return df.withColumn(out_col, mapping_expr[normalized_key])
