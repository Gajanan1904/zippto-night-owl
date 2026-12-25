"""Module B: Hourly Operations Intelligence (00:00–03:59 IST & Full 24h View)."""

from __future__ import annotations

import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from streamlit_app.components.charts import PALETTE, apply_clean_layout, make_hourly_heatmap
from streamlit_app.components.kpis import format_inr, render_kpi_badge
from streamlit_app.services.data_service import (
    load_hourly_city_matrix,
    load_hourly_operations,
    load_store_night_hour_zeros,
    load_stores_metadata,
)

st.title("Hourly Operations Intelligence")
render_kpi_badge("observed", "OBSERVED HISTORICAL DATA (SINCE LAUNCH)")

stores_meta = load_stores_metadata()
all_cities = sorted(stores_meta["city"].unique().tolist())

f1, f2, f3 = st.columns([2, 3, 1.5])
with f1:
    sel_cities = st.multiselect("Filter Cities", options=all_cities, default=all_cities)
with f2:
    avail_stores = stores_meta[stores_meta["city"].isin(sel_cities)]["store_id"].tolist()
    sel_stores = st.multiselect(
        "Filter Stores (optional)",
        options=avail_stores,
        default=[],
        help="Leave empty to include all stores in selected cities.",
    )
with f3:
    night_only = st.toggle("Night Hours Only (00–03)", value=True)

hourly_df = load_hourly_operations(
    cities=tuple(sel_cities) if sel_cities else None,
    store_ids=tuple(sel_stores) if sel_stores else None,
    night_only=night_only,
)

if hourly_df.empty:
    st.warning("No orders match the current city/store filter selection.")
    st.stop()

tot_orders = int(hourly_df["delivered_orders"].sum())
tot_var = float(hourly_df["variable_contribution"].sum())
tot_alloc = float(hourly_df["total_contribution"].sum())
avg_ot = float((hourly_df["delivered_orders"] * hourly_df["on_time_pct"]).sum() / tot_orders)

m1, m2, m3, m4 = st.columns(4)
m1.metric("Filtered Orders", f"{tot_orders:,}")
m2.metric("Variable Contribution", format_inr(tot_var), f"₹{tot_var / tot_orders:,.2f} / order")
m3.metric(
    "Total Contrib. (Pro-Rata Fixed)",
    format_inr(tot_alloc),
    f"₹{tot_alloc / tot_orders:,.2f} / order",
)
m4.metric("Weighted On-Time %", f"{avg_ot:.2f}%")

col_a, col_b = st.columns(2)
with col_a:
    fig_vol = px.bar(
        hourly_df,
        x="hour_ist",
        y="delivered_orders",
        color="day_part",
        color_discrete_map={"Night": PALETTE["night"], "Day": PALETTE["day"]},
        text="delivered_orders",
        labels={"hour_ist": "Hour of Day (IST)", "delivered_orders": "Delivered Orders"},
    )
    fig_vol.update_traces(texttemplate="%{text:,}", textposition="outside")
    st.plotly_chart(apply_clean_layout(fig_vol, "Order Volume by IST Hour", 380), width="stretch")

with col_b:
    fig_cpo = go.Figure()
    fig_cpo.add_trace(
        go.Bar(
            name="Variable Contrib / Order (₹)",
            x=hourly_df["hour_ist"],
            y=hourly_df["var_contrib_per_order"],
            marker_color=PALETTE["positive"],
        )
    )
    fig_cpo.add_trace(
        go.Bar(
            name="Total Contrib / Order (Allocated Fixed ₹)",
            x=hourly_df["hour_ist"],
            y=hourly_df["total_contrib_per_order"],
            marker_color=PALETTE["accent"],
        )
    )
    fig_cpo.add_hline(y=0, line_dash="dash", line_color="#64748B")
    fig_cpo.update_layout(barmode="group")
    fig_cpo.update_xaxes(title_text="Hour of Day (IST)")
    fig_cpo.update_yaxes(title_text="Contribution / Order (₹)")
    st.plotly_chart(apply_clean_layout(fig_cpo, "Hourly Contribution Margin per Order", 380), width="stretch")

col_c, col_d = st.columns(2)
with col_c:
    fig_cost = go.Figure()
    fig_cost.add_trace(go.Bar(name="Net Revenue", x=hourly_df["hour_ist"], y=hourly_df["net_revenue"], marker_color=PALETTE["positive"]))
    fig_cost.add_trace(go.Bar(name="Rider Cost", x=hourly_df["hour_ist"], y=-hourly_df["rider_cost"], marker_color=PALETTE["negative"]))
    fig_cost.add_trace(go.Bar(name="Packaging Cost", x=hourly_df["hour_ist"], y=-hourly_df["packaging_cost"], marker_color=PALETTE["warning"]))
    fig_cost.update_layout(barmode="relative")
    st.plotly_chart(apply_clean_layout(fig_cost, "Revenue vs Variable Cost Breakdown by Hour (₹)", 380), width="stretch")

with col_d:
    matrix_df = load_hourly_city_matrix(night_only=True)
    st.plotly_chart(make_hourly_heatmap(matrix_df), width="stretch")

st.subheader("Hourly Operational & Financial Table")
st.dataframe(hourly_df, width="stretch", hide_index=True)

with st.expander("Store-Night-Hour Zero-Order Gaps (03:00–03:59 Utilization Check)"):
    zeros_df = load_store_night_hour_zeros()
    st.caption(
        "Across 3,584 total store-night-hour slots (16 night stores × 56 nights × 4 hours), "
        "55 slots received 0 orders — concentrated heavily in Gurugram and Hyderabad between 02:00 and 03:59 IST."
    )
    st.dataframe(zeros_df, width="stretch", hide_index=True)
