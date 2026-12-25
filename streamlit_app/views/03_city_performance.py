"""Module C: City Performance & Store-Night Fixed-Cost Utilization."""

from __future__ import annotations

import plotly.express as px
import streamlit as st

from streamlit_app.components.charts import PALETTE, apply_clean_layout, make_store_breakeven_chart
from streamlit_app.components.kpis import format_inr, render_kpi_badge
from streamlit_app.services.data_service import (
    load_city_daily_trends,
    load_city_scorecard,
    load_store_performance,
    resolve_warehouse_mode,
)

st.title("City & Store-Level Performance Intelligence")
mode, _ = resolve_warehouse_mode()
render_kpi_badge(
    "offline" if mode == "offline" else "observed",
    "AGGREGATE OFFLINE SNAPSHOT" if mode == "offline" else "OBSERVED HISTORICAL DATA",
)

city_df = load_city_scorecard()
cities = sorted(city_df["city"].unique().tolist())

selected_city = st.selectbox("Select City for Deep Dive", options=["All Cities"] + cities)
city_arg = None if selected_city == "All Cities" else selected_city

night_city = city_df[city_df["is_night"] == True]  # noqa: E712
day_city = city_df[city_df["is_night"] == False]  # noqa: E712

if city_arg:
    n_row = night_city[night_city["city"] == city_arg].iloc[0]
    d_row = day_city[day_city["city"] == city_arg].iloc[0]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric(f"{city_arg} Night Orders", f"{int(n_row['delivered_orders']):,}", f"Day: {int(d_row['delivered_orders']):,}", delta_color="off")
    c2.metric("Night Net GMV", format_inr(float(n_row["net_gmv"])), f"Day: {format_inr(float(d_row['net_gmv']))}", delta_color="off")
    c3.metric(
        "Night Contribution",
        format_inr(float(n_row["total_contribution"])),
        f"{format_inr(float(n_row['contribution_per_order']), 2)} / order",
    )
    c4.metric(
        "Night On-Time & Refunds",
        f"{float(n_row['on_time_pct']):.1f}% On-Time",
        f"Refunds: {float(n_row['refund_rate_pct']):.2f}% vs Day {float(d_row['refund_rate_pct']):.2f}%",
        delta_color="off",
    )

st.subheader("All-City Scorecard (Night vs Day Since Launch)")
st.dataframe(
    city_df[
        [
            "city",
            "day_part",
            "delivered_orders",
            "unique_customers",
            "net_gmv",
            "aov",
            "net_revenue",
            "variable_contribution",
            "night_store_fixed_cost",
            "total_contribution",
            "contribution_per_order",
            "on_time_pct",
            "refund_rate_pct",
        ]
    ],
    width="stretch",
    hide_index=True,
    column_config={
        "city": "City",
        "day_part": "Window",
        "delivered_orders": st.column_config.NumberColumn("Orders", format="%d"),
        "unique_customers": st.column_config.NumberColumn("Customers", format="%d"),
        "net_gmv": st.column_config.NumberColumn("Net GMV (₹)", format="%,.0f"),
        "aov": st.column_config.NumberColumn("AOV (₹)", format="%,.2f"),
        "net_revenue": st.column_config.NumberColumn("Net Rev (₹)", format="%,.0f"),
        "variable_contribution": st.column_config.NumberColumn("Var. Contrib (₹)", format="%,.0f"),
        "night_store_fixed_cost": st.column_config.NumberColumn("Store Fixed (₹)", format="%,.0f"),
        "total_contribution": st.column_config.NumberColumn("Total Contrib (₹)", format="%,.2f"),
        "contribution_per_order": st.column_config.NumberColumn("Contrib / Order (₹)", format="%,.2f"),
        "on_time_pct": st.column_config.NumberColumn("On-Time %", format="%.2f%%"),
        "refund_rate_pct": st.column_config.NumberColumn("Refund %", format="%.2f%%"),
    },
)

trends_df = load_city_daily_trends(city=city_arg)
col_t1, col_t2 = st.columns(2)
with col_t1:
    fig_ord = px.line(
        trends_df,
        x="order_date_ist",
        y="delivered_orders",
        color="day_part",
        color_discrete_map={"Night": PALETTE["night"], "Day": PALETTE["day"]},
        labels={"order_date_ist": "Date (IST)", "delivered_orders": "Daily Delivered Orders"},
    )
    st.plotly_chart(apply_clean_layout(fig_ord, f"Daily Order Trajectory — {selected_city}", 390), width="stretch")

with col_t2:
    fig_con = px.line(
        trends_df[trends_df["since_launch"] == True],  # noqa: E712
        x="order_date_ist",
        y="total_contribution",
        color="day_part",
        color_discrete_map={"Night": PALETTE["night"], "Day": PALETTE["positive"]},
        labels={"order_date_ist": "Date (IST)", "total_contribution": "Daily Contribution (₹)"},
    )
    fig_con.add_hline(y=0, line_dash="dash", line_color="#64748B")
    st.plotly_chart(apply_clean_layout(fig_con, f"Daily Contribution (Post-Launch) — {selected_city}", 390), width="stretch")

st.subheader("Night-Enabled Store Utilization & Break-Even Analysis")
store_df = load_store_performance(city=city_arg)
st.plotly_chart(make_store_breakeven_chart(store_df), width="stretch")
st.dataframe(
    store_df[
        [
            "store_id",
            "city",
            "store_nights",
            "zero_order_store_nights",
            "total_night_orders",
            "avg_orders_per_night",
            "var_contrib_per_order",
            "fixed_night_cost",
            "total_contribution",
            "net_contrib_per_order",
            "breakeven_orders_per_night",
            "on_time_pct",
        ]
    ],
    width="stretch",
    hide_index=True,
    column_config={
        "store_id": "Store",
        "city": "City",
        "store_nights": st.column_config.NumberColumn("Nights", format="%d"),
        "zero_order_store_nights": st.column_config.NumberColumn("Zero-Order Nights", format="%d"),
        "total_night_orders": st.column_config.NumberColumn("Night Orders", format="%d"),
        "avg_orders_per_night": st.column_config.NumberColumn("Orders / Night", format="%.2f"),
        "var_contrib_per_order": st.column_config.NumberColumn("Var / Order (₹)", format="%,.2f"),
        "fixed_night_cost": st.column_config.NumberColumn("Fixed Cost (₹)", format="%,.0f"),
        "total_contribution": st.column_config.NumberColumn("Net Contrib (₹)", format="%,.2f"),
        "net_contrib_per_order": st.column_config.NumberColumn("Net / Order (₹)", format="%,.2f"),
        "breakeven_orders_per_night": st.column_config.NumberColumn("BE Orders / Night", format="%.1f"),
        "on_time_pct": st.column_config.NumberColumn("On-Time %", format="%.2f%%"),
    },
)
