"""Backward-compatible thin chart shims backed by unified `ui.charts` and `ui.tokens`."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from ui.charts import (
    ensure_plotly_template,
    make_city_margin_bars,
    make_exec_waterfall_chart,
    make_hourly_city_heatmap,
    make_store_utilisation_quadrant_scatter,
    prepare_figure,
)
from ui.tokens import COLORS

PALETTE: dict[str, str] = {
    "night": COLORS["accent"],
    "day": COLORS["neutral_data"],
    "positive": COLORS["pos"],
    "negative": COLORS["neg"],
    "warning": COLORS["warn"],
    "accent": COLORS["ai"],
}


def apply_clean_layout(fig: go.Figure, title: str, height: int = 400) -> go.Figure:
    """Apply canonical NIGHT OWL Plotly template and responsive margins."""
    ensure_plotly_template()
    return prepare_figure(fig, height=height)


def make_waterfall_chart(waterfall_df: pd.DataFrame, day_part: str) -> go.Figure:
    """Delegate unit economics contribution waterfall to `ui.charts`."""
    return make_exec_waterfall_chart(waterfall_df, day_part=day_part)


def make_city_comparison_chart(city_df: pd.DataFrame) -> go.Figure:
    """Delegate city margin comparison bar chart to `ui.charts`."""
    return make_city_margin_bars(city_df)


def make_hourly_heatmap(matrix_df: pd.DataFrame) -> go.Figure:
    """Delegate city x IST hour variable contribution heatmap to `ui.charts`."""
    return make_hourly_city_heatmap(matrix_df)


def make_store_breakeven_chart(store_df: pd.DataFrame) -> go.Figure:
    """Delegate store utilisation vs contribution scatter to `ui.charts`."""
    return make_store_utilisation_quadrant_scatter(store_df)
