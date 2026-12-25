"""Module E: Evidence-Based Recommendations & ETL Data Quality Audit."""

from __future__ import annotations

import streamlit as st

from streamlit_app.components.kpis import render_kpi_badge
from streamlit_app.services.data_service import load_audit_log, load_recommendations

st.title("Evidence-Based Management Recommendations & Data Audit")
render_kpi_badge("observed", "EVIDENCE-GROUNDED ACTION PLAN")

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
st.dataframe(audit_df, width="stretch", hide_index=True)
