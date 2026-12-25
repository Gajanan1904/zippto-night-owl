"""Reusable KPI card and status badge helpers for Streamlit."""

from __future__ import annotations

import streamlit as st


def format_inr(value: float, decimals: int = 0) -> str:
    """Format monetary amounts cleanly in INR."""
    sign = "-" if value < 0 else ""
    abs_val = abs(value)
    if decimals == 0:
        return f"{sign}₹{abs_val:,.0f}"
    return f"{sign}₹{abs_val:,.{decimals}f}"


def render_kpi_badge(kind: str, text: str) -> None:
    """Render semantic badge distinguishing Observed vs Assumed vs Modelled figures."""
    colors = {
        "observed": ("#0E3A2F", "#34D399", "OBSERVED HISTORICAL"),
        "assumed": ("#3B2F0E", "#FBBF24", "USER ASSUMPTION"),
        "modelled": ("#1E293B", "#60A5FA", "MODELLED ESTIMATE"),
    }
    bg, fg, default_label = colors.get(kind, colors["observed"])
    label = text or default_label
    st.markdown(
        f"""
        <span style="display:inline-block;padding:2px 10px;border-radius:999px;
        background:{bg};color:{fg};font-size:0.75rem;font-weight:700;letter-spacing:0.04em;">
        {label}
        </span>
        """,
        unsafe_allow_html=True,
    )
