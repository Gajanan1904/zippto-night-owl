"""Module D: Interactive Night Operations Scenario Simulator."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from streamlit_app.services.data_service import load_city_scorecard, resolve_warehouse_mode
from streamlit_app.services.simulator_service import (
    ScenarioAssumptions,
    build_baseline_from_city_row,
    simulate_scenario,
)
from ui.charts import make_scenario_bridge_chart
from ui.components import (
    assumptions_callout,
    chart,
    data_table,
    kpi_card,
    kpi_row,
    page_header,
    section,
)
from ui.formatters import count_ind, delta, inr, pct

mode, _ = resolve_warehouse_mode()
page_header(
    title="Scenario Simulator",
    subtitle="Test pricing, promo, rider cost, and dark-store levers against audited 8-week night baselines",
    status_label="Offline snapshot" if mode == "offline" else "Live · Neon PostgreSQL",
    status_tone="warn" if mode == "offline" else "pos",
    status_icon="wifi_off" if mode == "offline" else "database",
    secondary_label="Modelled · User Assumptions",
    secondary_tone="accent",
    secondary_icon="sliders",
)

city_df = load_city_scorecard()
scope_options = ["All Cities", "Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]

if "sim_reset_nonce" not in st.session_state:
    st.session_state["sim_reset_nonce"] = 0
if "saved_scenarios" not in st.session_state:
    st.session_state["saved_scenarios"] = []

col_inputs, col_results = st.columns([4.8, 7.2], gap="medium")

with col_inputs:
    section("Control levers")
    selected_scope = st.selectbox("Operating scope", options=scope_options, key="sim_scope")
    baseline = build_baseline_from_city_row(city_df, selected_scope=selected_scope)

    preset_options = [
        "Current Observed Baseline",
        "Reinstate ₹25 Delivery Fee (Volume Held Fixed)",
        "Consolidate HYD & GUR to 2 Night Stores Each (-4 Stores, Volume Fixed)",
        "Combined CFO Turnaround (₹25 Fee + 12 Night Stores + Zero Promo Stacking)",
    ]
    def _reset_simulator() -> None:
        st.session_state["sim_preset"] = preset_options[0]
        st.session_state["sim_scope"] = "All Cities"
        st.session_state["sim_reset_nonce"] = int(st.session_state.get("sim_reset_nonce", 0)) + 1

    p_top1, p_top2 = st.columns([3.2, 1.0])
    with p_top1:
        preset = st.selectbox("Preset scenario", options=preset_options, key="sim_preset")
    with p_top2:
        st.write("")
        st.button("Reset", key="sim_reset_btn", width="stretch", on_click=_reset_simulator)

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

    p_key = f"{selected_scope}_{preset}_{st.session_state['sim_reset_nonce']}"

    with st.container(border=True):
        st.caption("PRICING & PROMO")
        fee_input = st.slider(
            "Average delivery fee (₹ / order)",
            0.0,
            50.0,
            float(round(default_fee, 2)),
            1.0,
            key=f"fee_{p_key}",
        )
        aov_input = st.slider(
            "Average order value — GMV (₹)",
            300.0,
            800.0,
            float(round(default_aov, 2)),
            5.0,
            key=f"aov_{p_key}",
        )
        disc_mode = st.segmented_control(
            "Discount input basis",
            options=["₹ Amount", "% of AOV"],
            default="₹ Amount",
            key=f"dmode_{p_key}",
        ) or "₹ Amount"
        if disc_mode == "₹ Amount":
            disc_input = st.slider(
                "Average discount (₹ / order)",
                0.0,
                100.0,
                float(round(default_disc, 2)),
                0.5,
                key=f"disc_amt_{p_key}",
            )
        else:
            default_disc_pct = round(default_disc * 100.0 / max(aov_input, 1.0), 2)
            disc_pct_input = st.slider(
                "Average discount (% of AOV)",
                0.0,
                25.0,
                float(default_disc_pct),
                0.25,
                key=f"disc_pct_{p_key}",
            )
            disc_input = round(aov_input * (disc_pct_input / 100.0), 2)
            st.caption(f"Effective discount: {inr(disc_input, 2)} / order")

    with st.container(border=True):
        st.caption("DELIVERY COST & STAFFING")
        rider_input = st.slider(
            "Night rider cost (₹ / order)",
            30.0,
            80.0,
            float(round(default_rider, 2)),
            1.0,
            key=f"rider_{p_key}",
        )
        pkg_input = st.slider(
            "Packaging cost (₹ / order)",
            3.0,
            15.0,
            float(round(default_pkg, 2)),
            0.5,
            key=f"pkg_{p_key}",
        )
        store_cost_input = st.slider(
            "Night store rent (₹ / store-night)",
            500.0,
            3500.0,
            float(round(default_store_cost, 0)),
            100.0,
            key=f"scost_{p_key}",
        )

    with st.container(border=True):
        st.caption("STORE FOOTPRINT & VOLUME")
        active_stores_input = st.slider(
            "Active night-enabled stores",
            1,
            28,
            int(default_stores),
            1,
            key=f"stores_{p_key}",
        )
        vol_pct_input = st.slider(
            "Assumed night volume (% of observed baseline)",
            50,
            150,
            100,
            1,
            key=f"vol_{p_key}",
            help="Demand elasticity is NOT inferred automatically; vary explicitly to stress-test churn.",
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

base_margin_pct = (
    sim.baseline.total_contribution / sim.baseline.total_net_revenue * 100.0
    if sim.baseline.total_net_revenue
    else 0.0
)
sim_margin_pct = (
    sim.simulated.total_contribution / sim.simulated.total_net_revenue * 100.0
    if sim.simulated.total_net_revenue
    else 0.0
)
margin_pp_delta = sim_margin_pct - base_margin_pct
be_sn = sim.simulated.breakeven_orders_per_store_night
be_tot = sim.simulated.breakeven_orders_total

with col_results:
    section(f"Modelled results — {selected_scope}", "Baseline vs Simulated (8 weeks)")
    kpi_row(
        [
            kpi_card(
                label="Simulated Net Contribution",
                value=inr(sim.simulated.total_contribution, compact=True),
                delta_text=delta(sim.delta_contribution, kind="inr", basis="vs observed baseline", compact=True),
                tone="pos" if sim.simulated.total_contribution >= 0 else ("warn" if sim.delta_contribution > 0 else "neg"),
                meaning=f"Full: {inr(sim.simulated.total_contribution)} vs Baseline {inr(sim.baseline.total_contribution)}.",
            ),
            kpi_card(
                label="Simulated Net Margin",
                value=pct(sim_margin_pct, 1),
                delta_text=delta(margin_pp_delta, kind="pp", basis=f"vs baseline {pct(base_margin_pct, 1)}", decimals=1),
                tone="pos" if sim_margin_pct >= 0 else ("warn" if margin_pp_delta > 0 else "neg"),
                meaning=f"Break-even: {be_sn:.1f} orders/store-night." if be_sn is not None else "Break-even unreachable (var margin ≤ 0).",
            ),
            kpi_card(
                label="Simulated Contrib / Order",
                value=inr(sim.simulated.contribution_per_order, 2),
                delta_text=delta(
                    sim.delta_contribution_per_order,
                    kind="inr",
                    basis=f"vs baseline {inr(sim.baseline.contribution_per_order, 2)}",
                    decimals=2,
                ),
                tone="pos" if sim.simulated.contribution_per_order >= 0 else ("warn" if sim.delta_contribution_per_order > 0 else "neg"),
                meaning=f"Evaluated on {count_ind(sim.simulated.orders)} orders ({vol_pct_input}% of baseline).",
            ),
        ],
        columns=3,
    )

    section("Contribution bridge", "Baseline → individual lever impacts → Simulated")
    fig_bridge = make_scenario_bridge_chart(sim)
    be_txt = f"{be_tot:,.0f} total BE orders ({be_sn:.1f}/store-night)" if be_tot is not None and be_sn is not None else "Break-even unreachable"
    chart(
        fig_bridge,
        takeaway=(
            f"Modelled scenario moves 8-week night contribution from {inr(sim.baseline.total_contribution)} "
            f"to {inr(sim.simulated.total_contribution)} ({inr(sim.delta_contribution, signed=True)}); {be_txt}."
        ),
        height=310,
    )

    # Always-visible assumptions & limits (not hidden inside an expander)
    assumptions_callout(
        title="Assumptions and limits",
        tag="Modelled, not a forecast",
        bullets=[
            f"Anchored on {count_ind(sim.baseline.orders)} audited delivered night orders in {selected_scope} (2026-09-28 to 2026-11-22; 56 nights).",
            f"Order volume held linearly at {vol_pct_input}% of baseline ({count_ind(sim.simulated.orders)} orders); fee and store-consolidation elasticity is NOT auto-modelled.",
            "Only binary ₹0 vs ₹25 delivery fee was randomized historically (+14.86% orders/user lift at ₹0 fee); intermediate pricing churn must be piloted.",
        ],
    )

    # Save & compare scenarios in session state
    section("Save & compare scenarios")
    sv1, sv2, sv3 = st.columns([3.2, 1.2, 1.1])
    with sv1:
        default_name = f"{selected_scope} · Fee ₹{fee_input:.0f} · {active_stores_input} stores · {vol_pct_input}% vol"
        scen_name = st.text_input("Scenario label", value=default_name, key="sim_save_label", label_visibility="collapsed")
    with sv2:
        if st.button("Save scenario", key="sim_save_btn", width="stretch"):
            st.session_state["saved_scenarios"].append(
                {
                    "Scenario": scen_name.strip() or default_name,
                    "Scope": selected_scope,
                    "Stores": int(active_stores_input),
                    "Fee": inr(fee_input, 0),
                    "Vol %": f"{vol_pct_input}%",
                    "Simulated Contrib": inr(sim.simulated.total_contribution, 0),
                    "Delta vs Base": inr(sim.delta_contribution, 0, signed=True),
                    "Contrib / Order": inr(sim.simulated.contribution_per_order, 2),
                    "BE / Store-Night": f"{be_sn:.1f}" if be_sn is not None else "Unreachable",
                }
            )
    with sv3:
        if st.button("Clear saved", key="sim_clear_saved_btn", width="stretch", disabled=not st.session_state["saved_scenarios"]):
            st.session_state["saved_scenarios"] = []
            st.rerun()

    if st.session_state["saved_scenarios"]:
        saved_df = pd.DataFrame(st.session_state["saved_scenarios"])
        data_table(
            saved_df,
            column_config={
                "Scenario": st.column_config.TextColumn("Scenario", pinned=True, alignment="left"),
                "Scope": st.column_config.TextColumn("Scope", alignment="left"),
                "Stores": st.column_config.NumberColumn("Stores", format="%d"),
                "Fee": st.column_config.TextColumn("Fee", alignment="right"),
                "Vol %": st.column_config.TextColumn("Vol %", alignment="right"),
                "Simulated Contrib": st.column_config.TextColumn("Simulated Contrib", alignment="right"),
                "Delta vs Base": st.column_config.TextColumn("Δ vs Base", alignment="right"),
                "Contrib / Order": st.column_config.TextColumn("Contrib / Order", alignment="right"),
                "BE / Store-Night": st.column_config.TextColumn("BE / Store-Night", alignment="right"),
            },
        )

    section("Baseline vs modelled P&L ledger")
    pnl_rows = []
    for _, r in sim.breakdown_df.iterrows():
        line_name = str(r["Line Item"])
        b_val = float(r["Observed Baseline (₹)"])
        s_val = float(r["Modelled Estimate (₹)"])
        d_val = float(r["Variance (₹)"])
        var_pct = (d_val / abs(b_val) * 100.0) if abs(b_val) > 1e-9 else None
        pnl_rows.append(
            {
                "Line Item": line_name,
                "Baseline (Observed)": inr(b_val, 0, signed=b_val < 0),
                "Simulated (Modelled)": inr(s_val, 0, signed=s_val < 0),
                "Variance": inr(d_val, 0, signed=True),
                "Variance %": pct(var_pct, 1, signed=True) if var_pct is not None else "—",
            }
        )
    pnl_tbl = pd.DataFrame(pnl_rows)
    data_table(
        pnl_tbl,
        column_config={
            "Line Item": st.column_config.TextColumn("Line Item", pinned=True, alignment="left"),
            "Baseline (Observed)": st.column_config.TextColumn("Baseline (Observed)", alignment="right"),
            "Simulated (Modelled)": st.column_config.TextColumn("Simulated (Modelled)", alignment="right"),
            "Variance": st.column_config.TextColumn("Variance", alignment="right"),
            "Variance %": st.column_config.TextColumn("Variance %", alignment="right"),
        },
    )
