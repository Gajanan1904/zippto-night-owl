"""Module F & Customer Intelligence: Retention, Overlap, and Free-Delivery Experiment."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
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
    resolve_warehouse_mode,
)

st.title("Customer Quality & Free-Delivery Experiment Intelligence")
mode, _ = resolve_warehouse_mode()
render_kpi_badge(
    "offline" if mode == "offline" else "observed",
    "AGGREGATE OFFLINE SNAPSHOT (42,000 USERS)" if mode == "offline" else "OBSERVED EXPERIMENT & COHORT DATA (42,000 ASSIGNED USERS)",
)

exp_res = load_experiment_analysis()
itt = exp_res["itt_summary"]
unit_econ = exp_res["order_unit_economics"]
tests = exp_res["tests"]

free_row = itt[itt["experiment_group"] == "free_delivery"].iloc[0]
ctrl_row = itt[itt["experiment_group"] == "control"].iloc[0]
free_u = unit_econ[unit_econ["experiment_group"] == "free_delivery"].iloc[0]
ctrl_u = unit_econ[unit_econ["experiment_group"] == "control"].iloc[0]

st.subheader("1. Free-Delivery Experiment — Intention-to-Treat (ITT) Evaluation")
k1, k2, k3, k4 = st.columns(4)
k1.metric(
    "Free Delivery Orders / User",
    f"{float(free_row['night_orders_per_assigned_user']):.4f}",
    f"+{float(free_row['lift_orders_per_user_pct']):.2f}% vs Control ({float(ctrl_row['night_orders_per_assigned_user']):.4f})",
)
k2.metric(
    "Welch t-stat (Orders / User)",
    f"t = {tests['orders_per_user_t']:.2f}",
    f"p = {tests['orders_per_user_p']:.2e} | MDE ±{tests['orders_per_user_mde_80']:.4f}",
)
k3.metric(
    "Var. Contrib / User (Free)",
    format_inr(float(free_row["night_var_contrib_per_assigned_user"]), 2),
    f"{format_inr(float(tests['var_contrib_per_user_diff']), 2)} vs Control ({format_inr(float(ctrl_row['night_var_contrib_per_assigned_user']), 2)})",
)
k4.metric(
    "Var. Contrib Delta (Free − Ctrl)",
    format_inr(float(free_u["total_var_contrib"]) - float(ctrl_u["total_var_contrib"])),
    "Value-destructive fee giveaway",
    delta_color="off",
)

boot_ord = tests["orders_per_user_boot_ci95"]
boot_vc = tests["var_contrib_per_user_boot_ci95"]
day_ci = tests["day_orders_ci95"]
day_boot = tests["day_orders_boot_ci95"]

st.warning(
    f"**Statistical Summary & Day-Cannibalization Interpretation:** Free delivery caused a genuine "
    f"**+{float(free_row['lift_orders_per_user_pct']):.2f}%** lift in night orders per assigned user "
    f"(Welch 95% CI: **[{tests['orders_per_user_ci95'][0]:+.4f}, {tests['orders_per_user_ci95'][1]:+.4f}]**, "
    f"2,000-rep bootstrap 95% CI: **[{boot_ord[0]:+.4f}, {boot_ord[1]:+.4f}]**). "
    f"Waiving the ₹25 delivery fee reduced variable contribution per order from **₹{float(ctrl_u['avg_var_contrib']):,.2f}** "
    f"to **₹{float(free_u['avg_var_contrib']):,.2f}**, lowering variable contribution per assigned user by "
    f"**{format_inr(abs(tests['var_contrib_per_user_diff']), 2)}** "
    f"(Welch `t = {tests['var_contrib_per_user_t']:.2f}`, `p = {tests['var_contrib_per_user_p']:.2e}`, "
    f"bootstrap 95% CI `[{boot_vc[0]:+.2f}, {boot_vc[1]:+.2f}]`).\n\n"
    f"**Day-Order Spillover Caveat:** On daytime orders, `free_delivery` averaged `{tests['day_orders_free_mean']:.4f}` vs "
    f"`control` `{tests['day_orders_ctrl_mean']:.4f}` orders/user (diff `{tests['day_orders_diff']:+.4f}`, Welch `p = {tests['day_orders_p']:.3f}`, "
    f"Welch 95% CI `[{day_ci[0]:+.4f}, {day_ci[1]:+.4f}]`, bootstrap CI `[{day_boot[0]:+.4f}, {day_boot[1]:+.4f}]`, "
    f"80%-power MDE `±{tests['day_orders_mde_80']:.4f}` or `±{tests['day_orders_mde_80_pct']:.2f}%`). "
    f"**A non-significant p-value (`p = 0.275`) does not prove zero cannibalization** — small spillover effects inside the 95% CI cannot be ruled out, though negative spillover exceeding `{day_ci[0]:+.4f}` day orders/user is unsupported."
)

col_e1, col_e2 = st.columns([1.25, 1.0])
with col_e1:
    st.dataframe(
        itt[
            [
                "experiment_group",
                "assigned_users",
                "night_active_users",
                "night_orders",
                "night_orders_per_assigned_user",
                "night_conversion_rate_pct",
                "night_var_contrib_per_assigned_user",
                "lift_orders_per_user_pct",
            ]
        ],
        width="stretch",
        hide_index=True,
        column_config={
            "experiment_group": "Group",
            "assigned_users": st.column_config.NumberColumn("Assigned", format="%d"),
            "night_active_users": st.column_config.NumberColumn("Active", format="%d"),
            "night_orders": st.column_config.NumberColumn("Night Orders", format="%d"),
            "night_orders_per_assigned_user": st.column_config.NumberColumn("Orders / User", format="%.4f"),
            "night_conversion_rate_pct": st.column_config.NumberColumn("Conv %", format="%.2f%%"),
            "night_var_contrib_per_assigned_user": st.column_config.NumberColumn("Var Contrib / User", format="₹%,.2f"),
            "lift_orders_per_user_pct": st.column_config.NumberColumn("Lift %", format="%+.2f%%"),
        },
    )
with col_e2:
    city_exp_df = load_city_experiment_breakdown()
    fig_ce = px.bar(
        city_exp_df,
        x="city",
        y="total_var_contrib",
        color="experiment_group",
        barmode="group",
        color_discrete_map={"control": PALETTE["positive"], "free_delivery": PALETTE["warning"]},
        labels={"total_var_contrib": "Var. Contribution (₹)", "city": "City"},
    )
    fig_ce.update_yaxes(tickprefix="₹")
    st.plotly_chart(apply_clean_layout(fig_ce, "Variable Contribution by City × Arm", 370), width="stretch")

with st.expander("Exploratory Post-Hoc Power & Day-Cannibalization Sensitivity (Not Pre-Registered)"):
    st.caption(
        "No equivalence margin was pre-registered prior to experiment launch. The table below is strictly an illustrative "
        "post-hoc Two One-Sided Tests (TOST) & power sensitivity check on day orders per assigned user."
    )
    sens_df = pd.DataFrame(tests.get("cannibalization_sensitivity", []))
    if not sens_df.empty:
        st.dataframe(
            sens_df,
            width="stretch",
            hide_index=True,
            column_config={
                "margin_orders_per_user": st.column_config.NumberColumn("Illustrative ±Margin (Orders/User)", format="±%.2f"),
                "margin_pct_of_ctrl": st.column_config.NumberColumn("% of Control Day Orders", format="±%.2f%%"),
                "tost_p_value": st.column_config.NumberColumn("Post-Hoc TOST p-value", format="%.4e"),
                "detection_power_pct": st.column_config.NumberColumn("Power to Detect Margin", format="%.2f%%"),
            },
        )

st.subheader("2. Basket Economics Trap & Refund Root-Cause Test")
c_b1, c_b2 = st.columns(2)
with c_b1:
    basket_df = load_basket_diagnostics()
    st.caption(
        "At ₹0 delivery fee, variable break-even requires (GMV − Discount) ≥ ₹295.45. "
        "Combining free delivery with NIGHT15 causes 33.3% of orders to lose cash on variable costs alone."
    )
    st.dataframe(
        basket_df,
        width="stretch",
        hide_index=True,
        column_config={
            "delivery_fee": st.column_config.NumberColumn("Fee (₹)", format="₹%.0f"),
            "has_promo": "Has Promo",
            "orders": st.column_config.NumberColumn("Orders", format="%d"),
            "negative_var_orders": st.column_config.NumberColumn("Neg Var Orders", format="%d"),
            "negative_var_pct": st.column_config.NumberColumn("Neg Var %", format="%.2f%%"),
            "avg_gmv": st.column_config.NumberColumn("Avg GMV", format="₹%,.2f"),
            "avg_discount": st.column_config.NumberColumn("Avg Disc", format="₹%,.2f"),
            "avg_var_contrib": st.column_config.NumberColumn("Avg Var Contrib", format="₹%,.2f"),
            "total_var_contrib": st.column_config.NumberColumn("Total Var Contrib", format="₹%,.0f"),
        },
    )
with c_b2:
    delay_ref_df = load_delay_vs_refund()
    st.caption(
        "Hypothesis Test: Do late deliveries drive higher night refunds? "
        "No — delayed orders actually have a slightly lower refund-order % than on-time orders."
    )
    st.dataframe(
        delay_ref_df,
        width="stretch",
        hide_index=True,
        column_config={
            "day_part": "Window",
            "is_on_time": "On Time",
            "orders": st.column_config.NumberColumn("Orders", format="%d"),
            "refunded_orders": st.column_config.NumberColumn("Refunded Orders", format="%d"),
            "refund_order_pct": st.column_config.NumberColumn("Refund Order %", format="%.2f%%"),
            "refund_gmv_pct": st.column_config.NumberColumn("Refund GMV %", format="%.2f%%"),
        },
    )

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
    st.plotly_chart(apply_clean_layout(fig_seg, "Customer Overlap (Post-Launch)", 380), width="stretch")
    st.dataframe(
        seg_df,
        width="stretch",
        hide_index=True,
        column_config={
            "customer_segment": "Segment",
            "customers": st.column_config.NumberColumn("Customers", format="%d"),
            "customer_share_pct": st.column_config.NumberColumn("Share %", format="%.2f%%"),
            "avg_pre_launch_orders": st.column_config.NumberColumn("Pre-Launch Orders", format="%.2f"),
            "avg_day_orders_since_launch": st.column_config.NumberColumn("Day Orders / User", format="%.2f"),
            "avg_night_orders_since_launch": st.column_config.NumberColumn("Night Orders / User", format="%.2f"),
            "total_night_orders": st.column_config.NumberColumn("Night Orders", format="%d"),
            "total_night_gmv": st.column_config.NumberColumn("Night GMV (₹)", format="₹%,.0f"),
            "total_night_var_contrib": st.column_config.NumberColumn("Night Var Contrib (₹)", format="₹%,.0f"),
        },
    )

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
    fig_freq.update_xaxes(dtick=1)
    st.plotly_chart(apply_clean_layout(fig_freq, "Night Order Frequency Distribution", 380), width="stretch")
    st.dataframe(
        freq_df,
        width="stretch",
        hide_index=True,
        column_config={
            "night_order_count": st.column_config.NumberColumn("Night Orders Placed", format="%d"),
            "customer_count": st.column_config.NumberColumn("Customers", format="%d"),
        },
    )
