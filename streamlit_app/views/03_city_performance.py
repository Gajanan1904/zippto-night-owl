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
)

st.title("City & Store-Level Performance Intelligence")
render_kpi_badge("observed", "OBSERVED HISTORICAL DATA")

city_df = load_city_scorecard()
cities = sorted(city_df["city"].unique().tolist())

selected_city = st.selectbox("Select City for Deep Dive", options=["All Cities"] + cities)
city_arg = None if selected_city == "All Cities" else selected_city

night_city = city_df[city_df["is_night"] == True]  # noqa: E712
day_city = city_df[city_df["is_night"] == False]  # noqa: E712

if city_arg:
    n_row = night_city[night_city["city"] == city_arg].iloc[0]
    d_row = day_city[day_city["city"] == city_arg].iloc[0]
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric(f"{city_arg} Night Orders", f"{int(n_row['delivered_orders']):,}", f"Day: {int(d_row['delivered_orders']):,}", delta_color="off")
    c2.metric("Night Net GMV", format_inr(float(n_row["net_gmv"])), f"Day: {format_inr(float(d_row['net_gmv']))}", delta_color="off")
    c3.metric("Night Total Contribution", format_inr(float(n_row["total_contribution"])), f"₹{float(n_row['contribution_per_order']):,.2f} / order")
    c4.metric("Night On-Time %", f"{float(n_row['on_time_pct']):.2f}%", f"Day: {float(d_row['on_time_pct']):.2f}%")
    c5.metric("Night Refund Rate", f"{float(n_row['refund_rate_pct']):.2f}%", f"Day: {float(d_row['refund_rate_pct']):.2f}%", delta_color="inverse")

st.subheader("All-City Scorecard (Night vs Day Since Launch)")
st.dataframe(city_df, width="stretch", hide_index=True)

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
    st.plotly_chart(apply_clean_layout(fig_ord, f"Daily Order Trajectory — {selected_city}", 380), width="stretch")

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
    st.plotly_chart(apply_clean_layout(fig_con, f"Daily Contribution (Post-Launch) — {selected_city}", 380), width="stretch")

st.subheader("Night-Enabled Store Utilization & Break-Even Analysis")
store_df = load_store_performance(city=city_arg)
st.plotly_chart(make_store_breakeven_chart(store_df), width="stretch")
st.dataframe(store_df, width="stretch", hide_index=True)
