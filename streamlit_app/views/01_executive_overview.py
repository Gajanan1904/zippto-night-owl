"""Module A: Executive Overview & Twelve Mandatory Business Questions."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from config.settings import get_settings
from src.insights.ai_narrative import generate_grounded_executive_brief
from streamlit_app.components.charts import make_city_comparison_chart, make_waterfall_chart
from streamlit_app.components.kpis import format_inr, render_kpi_badge
from streamlit_app.services.data_service import (
    load_city_scorecard,
    load_executive_kpis,
    load_mandatory_questions,
    load_waterfall_data,
)

st.title("Executive Overview: Is Night Delivery Sustainable?")
render_kpi_badge("observed", "OBSERVED HISTORICAL DATA (WEEKS 1–16 & LAUNCH WEEKS 9–16)")
st.markdown(
    "Validated directly against PostgreSQL analytical views (`reporting.v_executive_kpis`) "
    "with Spark Gold Parquet reconciliation."
)

kpis_df = load_executive_kpis()
waterfall_df = load_waterfall_data()
city_df = load_city_scorecard()
mq_list = load_mandatory_questions()

night_row = kpis_df[kpis_df["day_part"] == "Night"].iloc[0]
day_row = kpis_df[kpis_df["day_part"] == "Day"].iloc[0]

q1_val = int(mq_list[0].data.iloc[0]["total_delivered_orders"])
q3_share = float(mq_list[2].data.iloc[0]["night_order_share_pct"])
q8_repeat = float(mq_list[7].data.iloc[0]["night_repeat_rate_pct"])
q12_lift = float(mq_list[11].data.loc[mq_list[11].data["experiment_group"] == "free_delivery", "lift_orders_per_user_pct"].iloc[0])
q7_worst = mq_list[6].data.iloc[0]

# Top Executive KPI Row
c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Total Delivered Orders (16w)", f"{q1_val:,}")
c2.metric("Night Order Share (Since Launch)", f"{q3_share:.2f}%", f"{int(night_row['delivered_orders']):,} night orders")
c3.metric("Night Gross GMV", format_inr(float(night_row["gross_gmv"])), f"Net: {format_inr(float(night_row['net_gmv']))}")
c4.metric(
    "Night Total Contribution",
    format_inr(float(night_row["total_contribution"])),
    f"₹{float(night_row['contribution_per_order']):,.2f} / order",
    delta_color="normal",
)
c5.metric(
    "Day Total Contribution",
    format_inr(float(day_row["total_contribution"])),
    f"₹{float(day_row['contribution_per_order']):,.2f} / order",
)

c6, c7, c8, c9, c10 = st.columns(5)
c6.metric("Night AOV vs Day AOV", f"₹{float(night_row['aov']):,.2f}", f"Day: ₹{float(day_row['aov']):,.2f}", delta_color="off")
c7.metric("Night On-Time % (15m SLA)", f"{float(night_row['on_time_pct']):.2f}%", f"Day (10m): {float(day_row['on_time_pct']):.2f}%")
c8.metric("Night Refund Rate", f"{float(night_row['refund_rate_pct']):.2f}%", f"Day: {float(day_row['refund_rate_pct']):.2f}%", delta_color="inverse")
c9.metric("Night Repeat Rate (≥2 orders)", f"{q8_repeat:.2f}%", "Habitual repeat cohort")
c10.metric("Free-Delivery Lift (ITT)", f"+{q12_lift:.2f}%", "Orders / assigned user")

# Grounded AI / Deterministic Narrative Brief
settings = get_settings()
brief = generate_grounded_executive_brief(
    verified_metrics={
        "night_total_contribution": float(night_row["total_contribution"]),
        "night_contribution_per_order": float(night_row["contribution_per_order"]),
        "day_contribution_per_order": float(day_row["contribution_per_order"]),
        "night_order_share_pct": q3_share,
        "night_var_cpo": float(night_row["variable_contribution"]) / int(night_row["delivered_orders"]),
        "experiment_lift_pct": q12_lift,
        "worst_city": str(q7_worst["city"]),
        "worst_city_cpo": float(q7_worst["contribution_per_order"]),
    },
    enable_llm=settings.enable_ai_narrative,
    api_key=settings.openai_api_key,
    model=settings.openai_model,
)
st.info(f"{brief['narrative']}\n\n_Briefing mode: `{brief['mode']}`_")

col_l, col_r = st.columns(2)
with col_l:
    st.plotly_chart(make_waterfall_chart(waterfall_df, "Night"), width="stretch")
with col_r:
    st.plotly_chart(make_city_comparison_chart(city_df), width="stretch")

st.subheader("Night vs. Day Unit Economics Comparison (Since Launch)")
display_df = kpis_df[
    [
        "day_part",
        "delivered_orders",
        "gross_gmv",
        "refunded_gmv",
        "net_gmv",
        "total_discounts",
        "total_delivery_fees",
        "net_revenue",
        "rider_cost",
        "packaging_cost",
        "variable_contribution",
        "night_store_fixed_cost",
        "total_contribution",
        "contribution_per_order",
        "on_time_pct",
        "refund_rate_pct",
    ]
].copy()
st.dataframe(display_df, width="stretch", hide_index=True)

st.subheader("Twelve Mandatory Business Questions (Reconciled Summary)")
parquet_present = (settings.gold_data_dir / "order_profitability").exists()
summary_rows = [
    {
        "Question": mq.question_id,
        "Metric": mq.title,
        "Verified Answer": mq.result_summary,
        "Validation Status": (
            "PASS (Spark+PG)"
            if mq.spark_reconciled
            else ("PASS (PG/Neon Live)" if not parquet_present else "CHECK")
        ),
        "Validation Note": mq.validation_note,
    }
    for mq in mq_list
]
st.dataframe(pd.DataFrame(summary_rows), width="stretch", hide_index=True)

with st.expander("Inspect Detailed Query Outputs for All 12 Questions"):
    selected_q = st.selectbox("Choose question", [f"{m.question_id}: {m.title}" for m in mq_list])
    idx = [f"{m.question_id}: {m.title}" for m in mq_list].index(selected_q)
    st.dataframe(mq_list[idx].data, width="stretch", hide_index=True)
