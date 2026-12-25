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
    resolve_warehouse_mode,
)

st.title("Hourly Operations Intelligence")
mode, _ = resolve_warehouse_mode()
render_kpi_badge(
    "offline" if mode == "offline" else "observed",
    "AGGREGATE OFFLINE SNAPSHOT (SINCE LAUNCH)" if mode == "offline" else "OBSERVED HISTORICAL DATA (SINCE LAUNCH)",
)

stores_meta = load_stores_metadata()
all_cities = sorted(stores_meta["city"].unique().tolist())

f1, f2, f3 = st.columns([2, 2.5, 1.5])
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
    night_only = st.toggle("Night Hours Only (00–03 IST)", value=True)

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
m2.metric("Variable Contrib", format_inr(tot_var), f"{format_inr(tot_var / tot_orders, 2)} / order")
m3.metric(
    "Allocated Fixed Contrib",
    format_inr(tot_alloc),
    f"{format_inr(tot_alloc / tot_orders, 2)} / order",
)
m4.metric("Weighted On-Time", f"{avg_ot:.2f}%")

col_a, col_b = st.columns(2)
with col_a:
    fig_vol = px.bar(
        hourly_df,
        x="hour_ist",
        y="delivered_orders",
        color="day_part",
        color_discrete_map={"Night": PALETTE["night"], "Day": PALETTE["day"]},
        text="delivered_orders",
        labels={"hour_ist": "Hour (IST)", "delivered_orders": "Delivered Orders"},
    )
    fig_vol.update_traces(texttemplate="%{text:,}", textposition="outside")
    fig_vol.update_xaxes(dtick=1 if night_only else 2)
    st.plotly_chart(apply_clean_layout(fig_vol, "Order Volume by IST Hour", 400), width="stretch")

with col_b:
    fig_cpo = go.Figure()
    fig_cpo.add_trace(
        go.Bar(
            name="Var. Contrib / Order",
            x=hourly_df["hour_ist"],
            y=hourly_df["var_contrib_per_order"],
            marker_color=PALETTE["positive"],
        )
    )
    fig_cpo.add_trace(
        go.Bar(
            name="Allocated Contrib / Order",
            x=hourly_df["hour_ist"],
            y=hourly_df["total_contrib_per_order"],
            marker_color=PALETTE["accent"],
        )
    )
    fig_cpo.add_hline(y=0, line_dash="dash", line_color="#64748B")
    fig_cpo.update_layout(barmode="group")
    fig_cpo.update_xaxes(title_text="Hour (IST)", dtick=1 if night_only else 2)
    fig_cpo.update_yaxes(title_text="Contribution / Order (₹)")
    st.plotly_chart(apply_clean_layout(fig_cpo, "Hourly Contribution Margin per Order", 400), width="stretch")

col_c, col_d = st.columns(2)
with col_c:
    fig_cost = go.Figure()
    fig_cost.add_trace(go.Bar(name="Net Revenue", x=hourly_df["hour_ist"], y=hourly_df["net_revenue"], marker_color=PALETTE["positive"]))
    fig_cost.add_trace(go.Bar(name="Rider Cost", x=hourly_df["hour_ist"], y=-hourly_df["rider_cost"], marker_color=PALETTE["negative"]))
    fig_cost.add_trace(go.Bar(name="Packaging Cost", x=hourly_df["hour_ist"], y=-hourly_df["packaging_cost"], marker_color=PALETTE["warning"]))
    fig_cost.update_layout(barmode="relative")
    fig_cost.update_xaxes(title_text="Hour (IST)", dtick=1 if night_only else 2)
    fig_cost.update_yaxes(title_text="Amount (₹)")
    st.plotly_chart(apply_clean_layout(fig_cost, "Revenue vs Variable Cost by Hour (₹)", 400), width="stretch")

with col_d:
    matrix_df = load_hourly_city_matrix(night_only=True)
    st.plotly_chart(make_hourly_heatmap(matrix_df), width="stretch")

st.subheader("Hourly Operational & Financial Summary")
st.dataframe(
    hourly_df[
        [
            "hour_ist",
            "day_part",
            "delivered_orders",
            "aov",
            "net_revenue",
            "rider_cost",
            "variable_contribution",
            "var_contrib_per_order",
            "total_contribution",
            "total_contrib_per_order",
            "on_time_pct",
        ]
    ],
    width="stretch",
    hide_index=True,
    column_config={
        "hour_ist": st.column_config.NumberColumn("Hour (IST)", format="%02d"),
        "day_part": "Window",
        "delivered_orders": st.column_config.NumberColumn("Orders", format="%d"),
        "aov": st.column_config.NumberColumn("AOV (₹)", format="%,.2f"),
        "net_revenue": st.column_config.NumberColumn("Net Rev (₹)", format="%,.0f"),
        "rider_cost": st.column_config.NumberColumn("Rider Cost (₹)", format="%,.0f"),
        "variable_contribution": st.column_config.NumberColumn("Var. Contrib (₹)", format="%,.0f"),
        "var_contrib_per_order": st.column_config.NumberColumn("Var / Order (₹)", format="%,.2f"),
        "total_contribution": st.column_config.NumberColumn("Alloc. Contrib (₹)", format="%,.0f"),
        "total_contrib_per_order": st.column_config.NumberColumn("Alloc / Order (₹)", format="%,.2f"),
        "on_time_pct": st.column_config.NumberColumn("On-Time %", format="%.2f%%"),
    },
)

with st.expander("Store-Night-Hour Zero-Order Gaps (03:00–03:59 Utilization Check)"):
    zeros_df = load_store_night_hour_zeros()
    st.caption(
        "Across 3,584 total store-night-hour slots (16 night stores × 56 nights × 4 hours), "
        "55 slots received 0 orders — concentrated heavily in Gurugram and Hyderabad between 02:00 and 03:59 IST."
    )
    st.dataframe(zeros_df, width="stretch", hide_index=True)
