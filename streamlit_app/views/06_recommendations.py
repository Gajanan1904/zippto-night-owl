"""Module E: Evidence-Based Recommendations Portfolio & ETL Data Lineage Audit."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from streamlit_app.services.data_service import (
    load_audit_log,
    load_recommendations,
    resolve_warehouse_mode,
)
from ui.charts import make_recommendations_quadrant
from ui.components import (
    chart,
    data_table,
    kpi_card,
    kpi_row,
    page_header,
    rec_decision_header,
    section,
    state_loading,
)
from ui.formatters import count_ind, inr

mode, _ = resolve_warehouse_mode()
page_header(
    title="Recommendations & Audit",
    subtitle="Action portfolio ranked by verified rupee impact alongside end-to-end data lineage",
    status_label="Offline snapshot" if mode == "offline" else "Live · Neon PostgreSQL",
    status_tone="warn" if mode == "offline" else "pos",
    status_icon="wifi_off" if mode == "offline" else "database",
    secondary_label="P0–P1 CFO Action Portfolio",
    secondary_tone="neutral",
    secondary_icon="compass",
)

with state_loading("Loading verified recommendations and ETL audit log..."):
    recs = load_recommendations()
    audit_df = load_audit_log()

# Deterministic UI metadata derived strictly from observed 8-week scope (52w/8w = 6.5x annualized basis)
_META_BY_SCOPE: dict[str, dict[str, object]] = {
    "Store Operations (Hyderabad & Gurugram)": {
        "short_label": "Consolidate HYD/GUR Hubs",
        "impact_8w_inr": 515200.0,
        "effort": "Medium",
        "effort_score": 3.0,
        "confidence": "High (Fixed Cost)",
        "owner": "VP City Operations",
        "page": "views/03_city_performance.py",
        "page_label": "View Store Break-Even Scatter",
        "formula": "4 stores consolidated × 56 nights × ₹2,300/night fixed store cost = ₹5,15,200 saved over 8 weeks.",
    },
    "Pricing & Growth Experiment": {
        "short_label": "End Blanket ₹0 Delivery",
        "impact_8w_inr": 293430.0,
        "effort": "Low",
        "effort_score": 1.2,
        "confidence": "High (RCT + Sim)",
        "owner": "Growth & Pricing Lead",
        "page": "views/04_customer_experiment.py",
        "page_label": "View Experiment ITT Proof",
        "formula": "RCT proves ₹0 fee lost ₹2,55,349 var contrib vs control; +₹10 avg fee step recovers +₹2,93,430 (₹25 base restores +₹3,93,765).",
    },
    "Basket Economics & Promo Governance": {
        "short_label": "Enforce ₹300 MOV Floor",
        "impact_8w_inr": 205000.0,
        "effort": "Low",
        "effort_score": 1.5,
        "confidence": "Medium-High (Obs.)",
        "owner": "Growth Marketing",
        "page": "views/04_customer_experiment.py",
        "page_label": "View Negative-Margin Trap",
        "formula": "At ₹0 fee, 3,545 orders with (GMV - Discount) < ₹295.45 lose cash before rent; 33.3% of stacked promos burn cash.",
    },
    "Hourly Staffing & Operating Hours": {
        "short_label": "Trim 03:00–03:59 Shift",
        "impact_8w_inr": 64243.0,
        "effort": "Medium",
        "effort_score": 2.6,
        "confidence": "Medium (Obs.)",
        "owner": "Ops Workforce Lead",
        "page": "views/02_hourly_operations.py",
        "page_label": "View Hourly Loss Chart",
        "formula": "03:00–03:59 IST captures 10.1% of volume (2,963 orders) and 44/55 zero-order store-night-hour slots (-₹64,243 allocated).",
    },
    "CRM & Fulfillment Quality": {
        "short_label": "Audit Night Refunds & CRM",
        "impact_8w_inr": 14000.0,
        "effort": "Low-Med",
        "effort_score": 2.1,
        "confidence": "Medium (Obs.)",
        "owner": "CRM & Fulfillment Lead",
        "page": "views/04_customer_experiment.py",
        "page_label": "View Overlap & Refund Test",
        "formula": "Closing half the 2.72% vs 1.81% refund gap recovers ~₹64,000 GMV (₹1,39,40,154 × 0.45pp) × 22% goods margin ≈ ₹14,000/8w.",
    },
}

enriched: list[dict[str, object]] = []
for idx, rec in enumerate(recs):
    meta = _META_BY_SCOPE.get(
        rec.target_scope,
        {
            "short_label": f"Action #{idx + 1}",
            "impact_8w_inr": 0.0,
            "effort": "Medium",
            "effort_score": 2.5,
            "confidence": "Exploratory",
            "owner": "Operations Lead",
            "page": "views/01_executive_overview.py",
            "page_label": "View Overview Proof",
            "formula": rec.expected_impact_basis,
        },
    )
    impact_8w = float(meta["impact_8w_inr"])
    enriched.append(
        {
            "id": f"rec_{idx}",
            "priority": rec.priority,
            "title": rec.title,
            "target_scope": rec.target_scope,
            "problem_evidence": rec.problem_evidence,
            "recommended_action": rec.recommended_action,
            "expected_impact_basis": rec.expected_impact_basis,
            "risk_or_caveat": rec.risk_or_caveat,
            "short_label": meta["short_label"],
            "impact_8w_inr": impact_8w,
            "impact_8w_lakh": round(impact_8w / 1_00_000.0, 2),
            "annualized_inr": impact_8w * (52.0 / 8.0),
            "effort": meta["effort"],
            "effort_score": meta["effort_score"],
            "confidence": meta["confidence"],
            "owner": meta["owner"],
            "page": meta["page"],
            "page_label": meta["page_label"],
            "formula": meta["formula"],
        }
    )

# Sort strictly by 8w rupee impact descending, then urgency
enriched.sort(key=lambda item: (-float(item["impact_8w_inr"]), str(item["priority"])))

if "rec_decisions" not in st.session_state:
    st.session_state["rec_decisions"] = {
        it["id"]: ("Accepted" if "P0" in str(it["priority"]) else "Pending")
        for it in enriched
    }

decisions: dict[str, str] = st.session_state["rec_decisions"]
accepted_items = [it for it in enriched if decisions.get(str(it["id"]), "Pending") == "Accepted"]
accepted_8w = sum(float(it["impact_8w_inr"]) for it in accepted_items)
accepted_ann = sum(float(it["annualized_inr"]) for it in accepted_items)

kpi_row(
    [
        kpi_card(
            label="Accepted Actions",
            value=f"{len(accepted_items)} / {len(enriched)}",
            delta_text=f"• {sum(1 for it in accepted_items if 'P0' in str(it['priority']))} P0 immediate levers selected",
            tone="pos" if accepted_items else "neutral",
            meaning="Toggle Accept / Reject on cards below to stage a custom CFO rollout.",
        ),
        kpi_card(
            label="Accepted 8-Week Lever Scope",
            value=inr(accepted_8w, compact=True),
            delta_text="▲ Unadjusted direct cost/revenue lever scope (vs ₹6.32 L loss)",
            tone="pos" if accepted_8w >= 631513 else "warn",
            meaning="Note: combined levers interact; run exact synergy in Scenario Simulator.",
        ),
        kpi_card(
            label="Annualized Linear Run-Rate",
            value=inr(accepted_ann, compact=True),
            delta_text="• Straight 6.5× scaling of 8-week post-launch period",
            tone="accent",
            meaning="Modelled linear extrapolation assuming demand retention & SLA guardrails.",
        ),
    ],
    columns=3,
)

section("Action portfolio", "Sorted by verified 8-week ₹ impact descending")
for item in enriched:
    rec_id = str(item["id"])
    cur_status = decisions.get(rec_id, "Pending")
    with st.container(border=True):
        rec_decision_header(
            priority=str(item["priority"]),
            title=str(item["title"]),
            target_scope=str(item["target_scope"]),
            impact_label=f"8w: {inr(float(item['impact_8w_inr']), compact=True)}",
            annualized_label=f"Ann: {inr(float(item['annualized_inr']), compact=True)}",
            effort=str(item["effort"]),
            confidence=str(item["confidence"]),
            owner=str(item["owner"]),
            status=cur_status,
        )
        st.markdown(f"**Action:** {item['recommended_action']}")
        c_act1, c_act2 = st.columns([4.4, 3.6], gap="medium")
        with c_act1:
            chosen_dec = st.segmented_control(
                "Decision",
                options=["Pending", "Accepted", "Rejected"],
                default=cur_status,
                key=f"rec_dec_{rec_id}",
                label_visibility="collapsed",
            )
            if chosen_dec and chosen_dec != cur_status:
                st.session_state["rec_decisions"][rec_id] = chosen_dec
                st.rerun()
        with c_act2:
            st.page_link(
                str(item["page"]),
                label=str(item["page_label"]),
                icon=":material/arrow_forward:",
            )

        with st.expander("How this was computed & analytical caveats"):
            st.markdown(f"- **Formula / Direct Basis:** {item['formula']}")
            st.markdown(f"- **Observed Evidence:** {item['problem_evidence']}")
            st.markdown(f"- **Expected Outcome:** {item['expected_impact_basis']}")
            st.markdown(f"- **Key Risk / Caveat:** {item['risk_or_caveat']}")

section("Impact vs operational effort", "Direct 8-week lever scope vs operational effort")
fig_rec = make_recommendations_quadrant(enriched)
chart(
    fig_rec,
    takeaway="Ending blanket ₹0 delivery and consolidating HYD/GUR hubs recover the highest ₹ impact at low-to-medium effort.",
    height=290,
    show_legend=True,
)

section("ETL pipeline & warehouse audit log", "Trust surface: source tables -> analytics lineage")
audit_tbl = pd.DataFrame(
    [
        {
            "Stage": str(r["stage_name"]),
            "Status": str(r["validation_result"]),
            "Source": str(r["source_table"]),
            "Input Rows": count_ind(int(r["original_row_count"])),
            "Output Rows": count_ind(int(r["processed_row_count"])),
            "Removed / Split": count_ind(int(r["removed_row_count"])),
            "Updated (IST)": str(r["recorded_at_ist"])[:19],
            "Rule": str(r["removal_reason"]),
        }
        for _, r in audit_df.iterrows()
    ]
)
data_table(
    audit_tbl,
    column_config={
        "Stage": st.column_config.TextColumn("Stage", pinned=True, width="medium", alignment="left"),
        "Status": st.column_config.TextColumn("Status", width="small", alignment="left"),
        "Source": st.column_config.TextColumn("Source Table", width="medium", alignment="left"),
        "Input Rows": st.column_config.TextColumn("Input", width="small", alignment="right"),
        "Output Rows": st.column_config.TextColumn("Output", width="small", alignment="right"),
        "Removed / Split": st.column_config.TextColumn("Removed", width="small", alignment="right"),
        "Updated (IST)": st.column_config.TextColumn("Updated (IST)", width="medium", alignment="left"),
        "Rule": st.column_config.TextColumn("Pipeline Rule & Outcome", width="medium", alignment="left"),
    },
    height=310,
)
