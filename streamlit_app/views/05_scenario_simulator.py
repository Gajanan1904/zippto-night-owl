"""Module D: Interactive Night Operations Scenario Simulator."""

from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

from streamlit_app.components.charts import PALETTE, apply_clean_layout
from streamlit_app.components.kpis import format_inr, render_kpi_badge
from streamlit_app.services.data_service import load_city_scorecard, resolve_warehouse_mode
from streamlit_app.services.simulator_service import (
    ScenarioAssumptions,
    build_baseline_from_city_row,
    simulate_scenario,
)

st.title("Night Operations Scenario Simulator")
st.markdown(
    "Model operational and pricing decisions against verified 8-week night baselines. "
    "**Simulated estimates strictly reflect user-specified assumptions and do not imply automatic demand elasticity.**"
)

mode, _ = resolve_warehouse_mode()
city_df = load_city_scorecard()
scope_options = ["All Cities", "Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]
selected_scope = st.selectbox("1. Select Operating Scope", options=scope_options)

baseline = build_baseline_from_city_row(city_df, selected_scope=selected_scope)

if "sim_reset_nonce" not in st.session_state:
    st.session_state["sim_reset_nonce"] = 0

ctrl_l, ctrl_r = st.columns([3.5, 1])
with ctrl_l:
    preset = st.radio(
        "Load Preset Scenario (or customize sliders below)",
        options=[
            "Current Observed Baseline",
            "Reinstate ₹25 Delivery Fee (Volume Held Fixed)",
            "Consolidate HYD & GUR to 2 Night Stores Each (-4 Stores, Volume Fixed)",
            "Combined CFO Turnaround (₹25 Fee + 12 Night Stores + Zero Promo Stacking)",
        ],
        horizontal=False,
    )
with ctrl_r:
    st.write("")
    if st.button("Reset Sliders to Preset", width="stretch"):
        st.session_state["sim_reset_nonce"] += 1
        st.rerun()

default_fee = baseline.avg_delivery_fee
default_disc = baseline.avg_discount
default_rider = baseline.rider_cost_per_order
default_pkg = baseline.packaging_cost_per_order
default_store_cost = baseline.night_store_cost_per_night
default_stores = baseline.active_stores
default_aov = baseline.aov

if preset == "Reinstate ₹25 Delivery Fee (Volume Held Fixed)":
    default_fee = 25.0
elif preset == "Consolidate HYD & GUR to 2 Night Stores Each (-4 Stores, Volume Fixed)":
    if selected_scope == "All Cities":
        default_stores = 12
    elif selected_scope in ("Hyderabad", "Gurugram"):
        default_stores = 2
elif preset == "Combined CFO Turnaround (₹25 Fee + 12 Night Stores + Zero Promo Stacking)":
    default_fee = 25.0
    default_disc = 5.0
    if selected_scope == "All Cities":
        default_stores = 12
    elif selected_scope in ("Hyderabad", "Gurugram"):
        default_stores = 2

st.divider()
col_inputs, col_results = st.columns([1.0, 1.45])

with col_inputs:
    render_kpi_badge("assumed", "USER-DEFINED ASSUMPTIONS")
    st.subheader("Operational & Pricing Levers")
    p_key = f"{selected_scope}_{preset}_{st.session_state['sim_reset_nonce']}"

    fee_input = st.slider(
        "Average Delivery Fee (₹ / order)",
        0.0,
        50.0,
        float(round(default_fee, 2)),
        1.0,
        key=f"fee_{p_key}",
    )
    aov_input = st.slider(
        "Average Order Value — GMV (₹)",
        300.0,
        800.0,
        float(round(default_aov, 2)),
        5.0,
        key=f"aov_{p_key}",
    )
    disc_mode = st.radio(
        "Discount Input Mode",
        options=["₹ Amount / Order", "% of AOV"],
        horizontal=True,
        key=f"dmode_{p_key}",
    )
    if disc_mode == "₹ Amount / Order":
        disc_input = st.slider(
            "Average Discount (₹ / order)",
            0.0,
            100.0,
            float(round(default_disc, 2)),
            0.5,
            key=f"disc_amt_{p_key}",
        )
    else:
        default_disc_pct = round(default_disc * 100.0 / max(aov_input, 1.0), 2)
        disc_pct_input = st.slider(
            "Average Discount (% of AOV)",
            0.0,
            25.0,
            float(default_disc_pct),
            0.25,
            key=f"disc_pct_{p_key}",
        )
        disc_input = round(aov_input * (disc_pct_input / 100.0), 2)
        st.caption(f"Effective discount: **₹{disc_input:.2f} / order**")

    rider_input = st.slider(
        "Night Rider Cost (₹ / order)",
        30.0,
        80.0,
        float(round(default_rider, 2)),
        1.0,
        key=f"rider_{p_key}",
    )
    pkg_input = st.slider(
        "Packaging Cost (₹ / order)",
        3.0,
        15.0,
        float(round(default_pkg, 2)),
        0.5,
        key=f"pkg_{p_key}",
    )
    store_cost_input = st.slider(
        "Night Store Operating Cost (₹ / store-night)",
        500.0,
        3500.0,
        float(round(default_store_cost, 0)),
        100.0,
        key=f"scost_{p_key}",
    )
    active_stores_input = st.slider(
        "Active Night-Enabled Stores",
        1,
        28,
        int(default_stores),
        1,
        key=f"stores_{p_key}",
    )
    vol_pct_input = st.slider(
        "Assumed Night Order Volume (% of Observed Baseline)",
        50,
        150,
        100,
        1,
        key=f"vol_{p_key}",
        help="Demand response is NOT automatically inferred when delivery fee changes; adjust explicitly to stress-test volume changes.",
    )
    simulated_orders = max(int(round(baseline.orders * (vol_pct_input / 100.0))), 1)

assumptions = ScenarioAssumptions(
    delivery_fee=fee_input,
    discount_amount=disc_input,
    rider_cost_per_order=rider_input,
    packaging_cost_per_order=pkg_input,
    night_store_cost_per_night=store_cost_input,
    active_stores=active_stores_input,
    order_volume=simulated_orders,
    aov=aov_input,
)
sim = simulate_scenario(baseline, assumptions)

with col_results:
    b_col, m_col = st.columns(2)
    with b_col:
        render_kpi_badge(
            "offline" if mode == "offline" else "observed",
            "OFFLINE AGGREGATE BASELINE" if mode == "offline" else "OBSERVED HISTORICAL BASELINE",
        )
    with m_col:
        render_kpi_badge("modelled", "MODELLED ESTIMATE")

    st.subheader(f"Simulation Results — {selected_scope} (8 Weeks / 56 Nights)")

    # 2x2 grid guarantees zero label/number truncation at all desktop, tablet, and mobile widths
    r1, r2 = st.columns(2)
    r1.metric(
        "Baseline Contribution",
        format_inr(sim.baseline.total_contribution),
        f"{format_inr(sim.baseline.contribution_per_order, 2)} / order",
    )
    r2.metric(
        "Simulated Contribution",
        format_inr(sim.simulated.total_contribution),
        f"{format_inr(sim.delta_contribution)} vs baseline",
    )

    r3, r4 = st.columns(2)
    r3.metric(
        "Simulated Contrib / Order",
        format_inr(sim.simulated.contribution_per_order, 2),
        f"{format_inr(sim.delta_contribution_per_order, 2)} / order vs baseline",
    )
    be_sn = sim.simulated.breakeven_orders_per_store_night
    be_tot = sim.simulated.breakeven_orders_total
    r4.metric(
        "Break-Even Orders / Store-Night",
        f"{be_sn:.1f}" if be_sn is not None else "Unreachable (Var ≤ 0)",
        f"Total BE: {be_tot:,.0f} orders" if be_tot is not None else "Raise margin or fee",
        delta_color="off",
    )

    fig_cmp = go.Figure(
        data=[
            go.Bar(
                name="Observed Baseline",
                x=["Net Revenue", "Variable Cost", "Fixed Store Cost", "Total Contribution"],
                y=[
                    sim.baseline.total_net_revenue,
                    sim.baseline.total_variable_cost,
                    sim.baseline.total_fixed_store_cost,
                    sim.baseline.total_contribution,
                ],
                marker_color=PALETTE["day"],
            ),
            go.Bar(
                name="Modelled Estimate",
                x=["Net Revenue", "Variable Cost", "Fixed Store Cost", "Total Contribution"],
                y=[
                    sim.simulated.total_net_revenue,
                    sim.simulated.total_variable_cost,
                    sim.simulated.total_fixed_store_cost,
                    sim.simulated.total_contribution,
                ],
                marker_color=PALETTE["night"],
            ),
        ]
    )
    fig_cmp.add_hline(y=0, line_dash="dash", line_color="#64748B")
    fig_cmp.update_layout(barmode="group")
    fig_cmp.update_yaxes(title_text="Amount (₹)")
    st.plotly_chart(apply_clean_layout(fig_cmp, "Observed Baseline vs. Modelled Scenario (₹)", 390), width="stretch")

    st.dataframe(
        sim.breakdown_df,
        width="stretch",
        hide_index=True,
        column_config={
            "Line Item": st.column_config.TextColumn("Line Item"),
            "Baseline (Observed 8w)": st.column_config.NumberColumn("Baseline (Observed, ₹)", format="%,.2f"),
            "Simulated (Modelled 8w)": st.column_config.NumberColumn("Simulated (Modelled, ₹)", format="%,.2f"),
            "Variance (Simulated - Baseline)": st.column_config.NumberColumn("Variance (₹)", format="%,.2f"),
            "Variance (%)": st.column_config.NumberColumn("Variance %", format="%.2f%%"),
        },
    )

    st.caption(
        "Governance Notice: Observed baseline reflects audited historical transactions (2026-09-28 to 2026-11-22). "
        "Because only ₹0 vs ₹25 delivery fees were experimentally tested, elasticity for intermediate pricing or "
        "store-consolidation catchment churn is explicitly left to user assumptions."
    )
