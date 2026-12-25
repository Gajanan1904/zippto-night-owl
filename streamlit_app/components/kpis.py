"""Reusable KPI card, banner, and formatting helpers for Streamlit."""

from __future__ import annotations

import streamlit as st


def format_inr(value: float, decimals: int = 0, signed: bool = False) -> str:
    """Format monetary amounts cleanly in INR with leading sign before currency symbol."""
    sign = "-" if value < 0 else ("+" if signed and value > 0 else "")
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
        "offline": ("#451A03", "#FBBF24", "OFFLINE AGGREGATE DEMO"),
    }
    bg, fg, default_label = colors.get(kind, colors["observed"])
    label = text or default_label
    st.markdown(
        f"""
        <span style="display:inline-block;padding:3px 11px;border-radius:999px;
        background:{bg};color:{fg};font-size:0.75rem;font-weight:700;letter-spacing:0.04em;
        margin-bottom:0.35rem;">
        {label}
        </span>
        """,
        unsafe_allow_html=True,
    )


def render_page_data_source_banner(mode: str, status_msg: str = "") -> None:
    """Display unmistakable warning banner whenever operating in offline fallback mode."""
    if mode == "offline":
        st.warning(
            "**DEMO / OFFLINE FALLBACK MODE ACTIVE** — Live Neon PostgreSQL warehouse is currently "
            "unreachable. All visuals below display verified **pre-computed aggregate summary metrics** "
            "(zero customer names, raw orders, or credentials). Live mode resumes automatically once Neon reconnects."
            + (f" _{status_msg}_" if status_msg else "")
        )
