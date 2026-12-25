"""Module E: Evidence-Based Recommendations & ETL Data Quality Audit."""

from __future__ import annotations

import streamlit as st

from streamlit_app.components.kpis import render_kpi_badge
from streamlit_app.services.data_service import (
    load_audit_log,
    load_recommendations,
    resolve_warehouse_mode,
)

st.title("Evidence-Based Management Recommendations & Data Audit")
mode, _ = resolve_warehouse_mode()
render_kpi_badge(
    "offline" if mode == "offline" else "observed",
    "OFFLINE AGGREGATE ACTION PLAN" if mode == "offline" else "EVIDENCE-GROUNDED ACTION PLAN",
)

recs = load_recommendations()
for idx, rec in enumerate(recs, start=1):
    with st.container(border=True):
        st.markdown(f"### {idx}. [{rec.priority}] {rec.title}")
        st.caption(f"Target Scope: **{rec.target_scope}**")
        c1, c2 = st.columns(2)
        with c1:
            st.markdown(f"**Problem Evidence (Observed Data):** {rec.problem_evidence}")
            st.markdown(f"**Recommended Action:** {rec.recommended_action}")
        with c2:
            st.markdown(f"**Expected Financial / Operational Basis:** {rec.expected_impact_basis}")
            st.markdown(f"**Key Risk / Analytical Caveat:** {rec.risk_or_caveat}")

st.divider()
st.subheader("ETL Pipeline Data Quality & Lineage Audit Log")
audit_df = load_audit_log()
st.dataframe(
    audit_df,
    width="stretch",
    hide_index=True,
    column_config={
        "stage_name": "Pipeline Stage",
        "source_table": "Source Table",
        "original_row_count": st.column_config.NumberColumn("Input Rows", format="%d"),
        "processed_row_count": st.column_config.NumberColumn("Output Rows", format="%d"),
        "removed_row_count": st.column_config.NumberColumn("Removed / Split", format="%d"),
        "removal_reason": st.column_config.TextColumn("Rule & Outcome", width="large"),
        "validation_result": "Status",
        "recorded_at_ist": "Recorded At (IST)",
    },
)
