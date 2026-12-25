"""Module F & Customer Intelligence: Retention, Overlap, and Free-Delivery Experiment."""

from __future__ import annotations

import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from streamlit_app.components.charts import PALETTE, apply_clean_layout
from streamlit_app.components.kpis import format_inr, render_kpi_badge
from streamlit_app.services.data_service import (
    load_basket_diagnostics,
    load_city_experiment_breakdown,
    load_customer_segments,
    load_delay_vs_refund,
    load_experiment_analysis,
    load_night_frequency_dist,
)

st.title("Customer Quality & Free-Delivery Experiment Intelligence")
render_kpi_badge("observed", "OBSERVED EXPERIMENT & COHORT DATA (42,000 ASSIGNED USERS)")

exp_res = load_experiment_analysis()
itt = exp_res["itt_summary"]
unit_econ = exp_res["order_unit_economics"]
tests = exp_res["tests"]

free_row = itt[itt["experiment_group"] == "free_delivery"].iloc[0]
ctrl_row = itt[itt["experiment_group"] == "control"].iloc[0]
free_u = unit_econ[unit_econ["experiment_group"] == "free_delivery"].iloc[0]
ctrl_u = unit_econ[unit_econ["experiment_group"] == "control"].iloc[0]

st.subheader("1. Free-Delivery Experiment — Intention-to-Treat (ITT) Evaluation")
k1, k2, k3, k4, k5 = st.columns(5)
k1.metric(
    "Free Delivery Orders / User",
    f"{float(free_row['night_orders_per_assigned_user']):.4f}",
    f"+{float(free_row['lift_orders_per_user_pct']):.2f}% vs Control",
)
k2.metric(
    "Control Orders / User",
    f"{float(ctrl_row['night_orders_per_assigned_user']):.4f}",
    f"{int(ctrl_row['assigned_users']):,} users",
    delta_color="off",
)
k3.metric(
    "Welch t-stat (Orders / User)",
    f"t = {tests['orders_per_user_t']:.2f}",
    f"p = {tests['orders_per_user_p']:.2e}",
)
k4.metric(
    "Var. Contrib / Assigned User (Free)",
    f"₹{float(free_row['night_var_contrib_per_assigned_user']):,.2f}",
    f"₹{tests['var_contrib_per_user_diff']:,.2f} vs Control (₹{float(ctrl_row['night_var_contrib_per_assigned_user']):,.2f})",
)
k5.metric(
    "Total Var. Contrib Delta (Free − Ctrl)",
    format_inr(float(free_u["total_var_contrib"]) - float(ctrl_u["total_var_contrib"])),
    "Value-destructive fee giveaway",
)

st.warning(
    f"**Causal Limitation & Paradox:** Free delivery caused a genuine **+{float(free_row['lift_orders_per_user_pct']):.2f}%** "
    f"lift in night orders per assigned user (95% CI: [{tests['orders_per_user_ci95'][0]:+.4f}, {tests['orders_per_user_ci95'][1]:+.4f}] orders/user) "
    f"with zero day-order cannibalization (day order difference = {tests['day_orders_diff']:+.3f}, p = {tests['day_orders_p']:.3f}). "
    f"However, waiving the ₹25 delivery fee reduced variable contribution per order from **₹{float(ctrl_u['avg_var_contrib']):,.2f}** "
    f"to **₹{float(free_u['avg_var_contrib']):,.2f}**, cutting variable contribution per assigned user by "
    f"**₹{abs(tests['var_contrib_per_user_diff']):,.2f}** (p = {tests['var_contrib_per_user_p']:.2e})."
)

col_e1, col_e2 = st.columns(2)
with col_e1:
    st.dataframe(itt, width="stretch", hide_index=True)
with col_e2:
    city_exp_df = load_city_experiment_breakdown()
    fig_ce = px.bar(
        city_exp_df,
        x="city",
        y="total_var_contrib",
        color="experiment_group",
        barmode="group",
        color_discrete_map={"control": PALETTE["positive"], "free_delivery": PALETTE["warning"]},
        labels={"total_var_contrib": "Total Night Variable Contribution (₹)", "city": "City"},
    )
    st.plotly_chart(apply_clean_layout(fig_ce, "Variable Contribution by City × Experiment Arm", 340), width="stretch")

st.subheader("2. Basket Economics Trap & Refund Root-Cause Test")
c_b1, c_b2 = st.columns(2)
with c_b1:
    basket_df = load_basket_diagnostics()
    st.caption(
        "At ₹0 delivery fee, variable break-even requires (GMV − Discount) ≥ ₹295.45. "
        "Combining free delivery with NIGHT15 causes 33.3% of orders to lose cash on variable costs alone."
    )
    st.dataframe(basket_df, width="stretch", hide_index=True)
with c_b2:
    delay_ref_df = load_delay_vs_refund()
    st.caption(
        "Hypothesis Test: Do late deliveries drive higher night refunds? "
        "No — delayed orders actually have a slightly lower refund-order % than on-time orders."
    )
    st.dataframe(delay_ref_df, width="stretch", hide_index=True)

st.subheader("3. Customer Segmentation, Overlap & Repeat Purchase Depth")
city_filter = st.selectbox("Filter Customer Metrics by City", ["All Cities", "Bengaluru", "Mumbai", "Gurugram", "Hyderabad"])
c_arg = None if city_filter == "All Cities" else city_filter

seg_df = load_customer_segments(city=c_arg)
freq_df = load_night_frequency_dist(city=c_arg)

col_c1, col_c2 = st.columns(2)
with col_c1:
    fig_seg = px.bar(
        seg_df,
        x="customer_segment",
        y="customers",
        color="customer_segment",
        text="customer_share_pct",
        labels={"customers": "Customers", "customer_segment": "Segment"},
    )
    fig_seg.update_traces(texttemplate="%{text:.1f}%", textposition="outside")
    fig_seg.update_layout(showlegend=False)
    st.plotly_chart(apply_clean_layout(fig_seg, "Customer Overlap (Post-Launch)", 360), width="stretch")
    st.dataframe(seg_df, width="stretch", hide_index=True)

with col_c2:
    fig_freq = px.bar(
        freq_df,
        x="night_order_count",
        y="customer_count",
        color_discrete_sequence=[PALETTE["night"]],
        text="customer_count",
        labels={"night_order_count": "Night Orders Placed (8 Weeks)", "customer_count": "Customers"},
    )
    fig_freq.update_traces(texttemplate="%{text:,}", textposition="outside")
    st.plotly_chart(apply_clean_layout(fig_freq, "Night Order Frequency Distribution", 360), width="stretch")
    st.dataframe(freq_df, width="stretch", hide_index=True)
