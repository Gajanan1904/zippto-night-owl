"""Module F & Customer Intelligence: Retention, Overlap, and Free-Delivery Experiment."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from streamlit_app.services.data_service import (
    load_basket_diagnostics,
    load_city_experiment_breakdown,
    load_customer_segments,
    load_delay_vs_refund,
    load_experiment_analysis,
    load_night_frequency_dist,
    resolve_warehouse_mode,
)
from ui.charts import (
    make_city_experiment_bars,
    make_customer_overlap_stacked_bar,
    make_experiment_order_ci_chart,
    make_experiment_var_ci_chart,
    make_night_frequency_bar,
)
from ui.components import (
    assumptions_callout,
    chart,
    data_table,
    experiment_arm_card,
    kpi_card,
    kpi_row,
    page_header,
    section,
    state_loading,
)
from ui.formatters import count_ind, inr, pct

mode, _ = resolve_warehouse_mode()
page_header(
    title="Customers & Experiment",
    subtitle="Evaluate Intention-to-Treat lift, unit-margin dilution, customer overlap, and repeat night depth",
    status_label="Offline snapshot" if mode == "offline" else "Live · Neon PostgreSQL",
    status_tone="warn" if mode == "offline" else "pos",
    status_icon="wifi_off" if mode == "offline" else "database",
    secondary_label="ITT · 42,000 Assigned Users",
    secondary_tone="accent",
    secondary_icon="users",
)

with state_loading("Loading free-delivery experiment and customer cohort analytics..."):
    exp_res = load_experiment_analysis()
    city_exp_df = load_city_experiment_breakdown()
    basket_df = load_basket_diagnostics()
    delay_ref_df = load_delay_vs_refund()

itt = exp_res["itt_summary"]
unit_econ = exp_res["order_unit_economics"]
tests = exp_res["tests"]

free_row = itt[itt["experiment_group"] == "free_delivery"].iloc[0]
ctrl_row = itt[itt["experiment_group"] == "control"].iloc[0]
free_u = unit_econ[unit_econ["experiment_group"] == "free_delivery"].iloc[0]
ctrl_u = unit_econ[unit_econ["experiment_group"] == "control"].iloc[0]

section("Free-delivery experiment (Intention-to-Treat)", "All 42,000 assigned users retained in denominator")

arm_c, arm_t = st.columns(2, gap="medium")
with arm_c:
    experiment_arm_card(
        arm_name="Control Arm (₹25 Delivery Fee)",
        badge_label="Baseline Arm",
        badge_tone="neutral",
        n_assigned=count_ind(int(ctrl_row["assigned_users"])),
        orders_per_user=f"{float(ctrl_row['night_orders_per_assigned_user']):.4f}",
        conv_pct=pct(float(ctrl_row["night_conversion_rate_pct"]), 1),
        repeat_pct=pct(float(ctrl_row["night_repeat_rate_among_active_pct"]), 1),
        var_cpo=inr(float(ctrl_u["avg_var_contrib"]), 2),
        var_per_user=inr(float(ctrl_row["night_var_contrib_per_assigned_user"]), 2),
        net_alloc_contrib=inr(float(ctrl_row["night_allocated_contribution"]), 0),
        highlight=False,
    )
with arm_t:
    experiment_arm_card(
        arm_name="Free Delivery Arm (₹0 Delivery Fee)",
        badge_label="Significant Vol Lift / Net Dilutive",
        badge_tone="accent",
        n_assigned=count_ind(int(free_row["assigned_users"])),
        orders_per_user=f"{float(free_row['night_orders_per_assigned_user']):.4f}",
        conv_pct=pct(float(free_row["night_conversion_rate_pct"]), 1),
        repeat_pct=pct(float(free_row["night_repeat_rate_among_active_pct"]), 1),
        var_cpo=inr(float(free_u["avg_var_contrib"]), 2),
        var_per_user=inr(float(free_row["night_var_contrib_per_assigned_user"]), 2),
        net_alloc_contrib=inr(float(free_row["night_allocated_contribution"]), 0),
        highlight=True,
    )

ord_ci = tests["orders_per_user_ci95"]
ord_boot = tests["orders_per_user_boot_ci95"]
vc_ci = tests["var_contrib_per_user_ci95"]
vc_boot = tests["var_contrib_per_user_boot_ci95"]
conv_ci = tests["conversion_ci95_pp"]
day_ci = tests["day_orders_ci95"]
day_boot = tests["day_orders_boot_ci95"]

kpi_row(
    [
        kpi_card(
            label="Night Orders / User · Significant",
            value=f"+{float(free_row['lift_orders_per_user_pct']):.1f}%",
            delta_text=f"▲ +{float(tests['orders_per_user_diff']):.4f}/user (p = {tests['orders_per_user_p']:.2e})",
            tone="pos",
            meaning=f"Welch 95% CI [{ord_ci[0]:+.4f}, {ord_ci[1]:+.4f}] · Boot [{ord_boot[0]:+.4f}, {ord_boot[1]:+.4f}] · MDE ±{tests['orders_per_user_mde_80']:.4f}.",
            icon_name="trending_up",
        ),
        kpi_card(
            label="Var Contrib / User · Significant Loss",
            value=inr(float(tests["var_contrib_per_user_diff"]), 2, signed=True),
            delta_text=f"▼ {inr(float(free_row['night_var_contrib_per_assigned_user']), 2)} vs {inr(float(ctrl_row['night_var_contrib_per_assigned_user']), 2)} (p = {tests['var_contrib_per_user_p']:.2e})",
            tone="neg",
            meaning=f"Welch 95% CI [{vc_ci[0]:+.2f}, {vc_ci[1]:+.2f}] · Boot [{vc_boot[0]:+.2f}, {vc_boot[1]:+.2f}] · Total -₹2.55 L gap.",
            icon_name="trending_down",
        ),
        kpi_card(
            label="Night Conversion · Inconclusive",
            value="No measurable lift",
            delta_text=f"• 21.5% vs 21.2% · p = {tests['conversion_p']:.3f} (>= 0.05)",
            tone="warn",
            meaning=f"CI [{conv_ci[0]:+.2f}, {conv_ci[1]:+.2f}] pp crosses zero (MDE ±{tests['conversion_mde_80_pp']:.2f} pp); lift came from repeat depth.",
            icon_name="alert_triangle",
        ),
        kpi_card(
            label="Day Spillover · Inconclusive",
            value="No measurable shift",
            delta_text=f"• Diff {tests['day_orders_diff']:+.4f}/user · p = {tests['day_orders_p']:.3f}",
            tone="warn",
            meaning=f"CI [{day_ci[0]:+.4f}, {day_ci[1]:+.4f}] · MDE ±{tests['day_orders_mde_80']:.4f} (±{tests['day_orders_mde_80_pct']:.1f}%). Non-sig != zero.",
            icon_name="alert_triangle",
        ),
    ],
    columns=4,
)

ci_col1, ci_col2 = st.columns(2, gap="medium")
with ci_col1:
    section("95% CI on order rates (Welch & Bootstrap)", "Bars indicate uncertainty; dashed line marks zero effect")
    chart(
        make_experiment_order_ci_chart(tests),
        takeaway=(
            f"Night order lift is clear of zero (Welch [{ord_ci[0]:+.4f}, {ord_ci[1]:+.4f}], n=42,000); "
            f"daytime difference spans zero (p={tests['day_orders_p']:.3f}) and cannot prove zero cannibalisation."
        ),
        height=250,
        show_legend=False,
    )
with ci_col2:
    section("95% CI on variable contribution / user (₹)", "Net economic loss from waiving ₹25 delivery fee")
    chart(
        make_experiment_var_ci_chart(tests),
        takeaway=(
            f"Waiving delivery fees cost ₹{abs(float(tests['var_contrib_per_user_diff'])):.2f}/user "
            f"(Welch 95% CI [{vc_ci[0]:+.2f}, {vc_ci[1]:+.2f}]; Boot CI [{vc_boot[0]:+.2f}, {vc_boot[1]:+.2f}])."
        ),
        height=250,
        show_legend=False,
    )

assumptions_callout(
    title="Experiment scope, limitations & statistical caveats",
    tag="Experimental evidence · Not zero-cannibalisation proof",
    bullets=[
        "Sample & duration: n = 42,000 assigned users (21,098 Free Delivery vs 20,902 Control) across all 4 cities over 8 post-launch weeks (2026-09-28 to 2026-11-22).",
        f"Day-cannibalisation caveat: Non-significant p = {tests['day_orders_p']:.3f} (diff {tests['day_orders_diff']:+.4f} day orders/user, 95% CI [{day_ci[0]:+.4f}, {day_ci[1]:+.4f}], Boot CI [{day_boot[0]:+.4f}, {day_boot[1]:+.4f}]) does NOT prove zero spillover.",
        f"Confounder & sensitivity bounds: Power MDE at 80% is ±{tests['day_orders_mde_80']:.4f} day orders/user (±{tests['day_orders_mde_80_pct']:.2f}% of control); fixed store rent (₹2,300/store-night) was shared uniformly across the launch period.",
    ],
)

ec_col1, ec_col2 = st.columns([1.05, 1.0], gap="medium")
with ec_col1:
    section("Variable contribution by City × Arm", "Zero-based comparison of fee giveaway cost across markets")
    chart(
        make_city_experiment_bars(city_exp_df),
        takeaway=(
            "Every city produced less total variable contribution in Free Delivery than Control despite higher order count."
        ),
        height=300,
    )
with ec_col2:
    section("Intention-to-Treat ledger", "Preserves assigned users with zero night orders")
    itt_tbl = pd.DataFrame(
        [
            {
                "Group": "Free Delivery (₹0)" if str(r["experiment_group"]) == "free_delivery" else "Control (₹25)",
                "Assigned": count_ind(int(r["assigned_users"])),
                "Active": count_ind(int(r["night_active_users"])),
                "Night Orders": count_ind(int(r["night_orders"])),
                "Orders / User": f"{float(r['night_orders_per_assigned_user']):.4f}",
                "Var / User": inr(float(r["night_var_contrib_per_assigned_user"]), 2),
                "Vol Lift": pct(float(r["lift_orders_per_user_pct"]), 2, signed=True),
            }
            for _, r in itt.iterrows()
        ]
    )
    data_table(
        itt_tbl,
        column_config={
            "Group": st.column_config.TextColumn("Group", pinned=True, alignment="left"),
            "Assigned": st.column_config.TextColumn("Assigned", alignment="right"),
            "Active": st.column_config.TextColumn("Active", alignment="right"),
            "Night Orders": st.column_config.TextColumn("Night Orders", alignment="right"),
            "Orders / User": st.column_config.TextColumn("Orders / User", alignment="right"),
            "Var / User": st.column_config.TextColumn("Var / User", alignment="right"),
            "Vol Lift": st.column_config.TextColumn("Vol Lift", alignment="right"),
        },
    )

sens_df = pd.DataFrame(tests.get("cannibalization_sensitivity", []))
with st.expander("Exploratory Post-Hoc TOST & Power Sensitivity (Not Pre-Registered)"):
    st.caption(
        "No equivalence margin was pre-registered prior to launch. Bounds below evaluate exploratory post-hoc "
        "Two One-Sided Tests (TOST) and 80%-power sensitivity on daytime orders per assigned user."
    )
    if not sens_df.empty:
        sens_tbl = pd.DataFrame(
            [
                {
                    "Illustrative Margin": f"±{float(r['margin_orders_per_user']):.2f} orders/user",
                    "% Control Day Mean": f"±{float(r['margin_pct_of_ctrl']):.2f}%",
                    "Post-Hoc TOST p": f"{float(r['tost_p_value']):.4e}",
                    "Detection Power": pct(float(r["detection_power_pct"]), 2),
                }
                for _, r in sens_df.iterrows()
            ]
        )
        data_table(
            sens_tbl,
            column_config={
                "Illustrative Margin": st.column_config.TextColumn("Margin", pinned=True, alignment="left"),
                "% Control Day Mean": st.column_config.TextColumn("% of Control", alignment="right"),
                "Post-Hoc TOST p": st.column_config.TextColumn("TOST p-value", alignment="right"),
                "Detection Power": st.column_config.TextColumn("Power", alignment="right"),
            },
        )

section("Customer segmentation, overlap & repeat depth", "8-week post-launch cohort structure by city")

if "cust_city_nonce" not in st.session_state:
    st.session_state["cust_city_nonce"] = 0
c_nonce = st.session_state["cust_city_nonce"]

cc1, cc2 = st.columns([6.5, 1.2], gap="medium")
with cc1:
    c_pill = st.pills(
        "Filter customer cohorts by city",
        options=["All Cities", "Bengaluru", "Mumbai", "Gurugram", "Hyderabad"],
        default="All Cities",
        key=f"cust_city_pill_{c_nonce}",
    )
with cc2:
    st.write("")
    if st.button("Reset", key="cust_city_reset", width="stretch"):
        st.session_state["cust_city_nonce"] += 1
        st.rerun()

sel_cust_city = c_pill or "All Cities"
c_arg = None if sel_cust_city == "All Cities" else str(sel_cust_city)

with state_loading("Querying customer segment overlap and repeat depth..."):
    seg_df = load_customer_segments(city=c_arg)
    freq_df = load_night_frequency_dist(city=c_arg)

seg_idx = seg_df.set_index("customer_segment")
nd_row = seg_idx.loc["Night + Day"] if "Night + Day" in seg_idx.index else None
no_row = seg_idx.loc["Night Only"] if "Night Only" in seg_idx.index else None
do_row = seg_idx.loc["Day Only"] if "Day Only" in seg_idx.index else None
in_row = seg_idx.loc["Inactive Since Launch"] if "Inactive Since Launch" in seg_idx.index else None

nd_cpo = (float(nd_row["total_night_var_contrib"]) / max(int(nd_row["total_night_orders"]), 1)) if nd_row is not None else 0.0
no_cpo = (float(no_row["total_night_var_contrib"]) / max(int(no_row["total_night_orders"]), 1)) if no_row is not None else 0.0
non_night_cust = (int(do_row["customers"]) if do_row is not None else 0) + (int(in_row["customers"]) if in_row is not None else 0)
non_night_share = (float(do_row["customer_share_pct"]) if do_row is not None else 0.0) + (
    float(in_row["customer_share_pct"]) if in_row is not None else 0.0
)

kpi_row(
    [
        kpi_card(
            label=f"Night + Day Overlap ({pct(float(nd_row['customer_share_pct']), 1) if nd_row is not None else '0.0%'})",
            value=count_ind(int(nd_row["customers"])) if nd_row is not None else "0",
            delta_text=f"▲ {count_ind(int(nd_row['total_night_orders'])) if nd_row is not None else '0'} orders · {inr(nd_cpo, 2)} var/order",
            tone="pos",
            meaning=f"Core multi-window loyalists: {float(nd_row['avg_day_orders_since_launch']):.2f} day + {float(nd_row['avg_night_orders_since_launch']):.2f} night orders/user.",
            icon_name="users",
        ),
        kpi_card(
            label=f"Night-Only Cohort ({pct(float(no_row['customer_share_pct']), 1) if no_row is not None else '0.0%'})",
            value=count_ind(int(no_row["customers"])) if no_row is not None else "0",
            delta_text=f"• {count_ind(int(no_row['total_night_orders'])) if no_row is not None else '0'} orders · {inr(no_cpo, 2)} var/order",
            tone="accent",
            meaning=f"Exclusive night shoppers post-launch (zero daytime orders); averages {float(no_row['avg_night_orders_since_launch']):.2f} night orders/user." if no_row is not None else "Exclusive night shoppers post-launch.",
            icon_name="moon",
        ),
        kpi_card(
            label=f"Non-Night Assigned Base ({pct(non_night_share, 1)})",
            value=count_ind(non_night_cust),
            delta_text="• Day Only + Inactive · 0 night orders (in ITT base)",
            tone="neutral",
            meaning=f"Day-only customers average {float(do_row['avg_day_orders_since_launch']):.2f} daytime orders with zero midnight conversion.",
            icon_name="store",
        ),
    ],
    columns=3,
)

cs1, cs2 = st.columns(2, gap="medium")
with cs1:
    section("Customer overlap composition (100% stacked)", "Share of assigned base by daytime and night activity")
    chart(
        make_customer_overlap_stacked_bar(seg_df),
        takeaway=(
            f"Night buyers represent {pct((float(nd_row['customer_share_pct']) if nd_row is not None else 0) + (float(no_row['customer_share_pct']) if no_row is not None else 0), 1)} "
            f"of the assigned base; most night volume comes from existing daytime regulars."
        ),
        height=230,
        show_legend=True,
    )
    seg_tbl = pd.DataFrame(
        [
            {
                "Segment": str(r["customer_segment"]),
                "Customers": count_ind(int(r["customers"])),
                "Share %": pct(float(r["customer_share_pct"]), 1),
                "Night Orders": count_ind(int(r["total_night_orders"])),
                "Night Var/Order": inr(
                    float(r["total_night_var_contrib"]) / max(int(r["total_night_orders"]), 1),
                    2,
                )
                if int(r["total_night_orders"]) > 0
                else "—",
                "Night GMV": inr(float(r["total_night_gmv"]), 0) if float(r["total_night_gmv"]) > 0 else "₹0",
            }
            for _, r in seg_df.iterrows()
        ]
    )
    data_table(
        seg_tbl,
        column_config={
            "Segment": st.column_config.TextColumn("Segment", pinned=True, alignment="left"),
            "Customers": st.column_config.TextColumn("Customers", alignment="right"),
            "Share %": st.column_config.TextColumn("Share", alignment="right"),
            "Night Orders": st.column_config.TextColumn("Night Orders", alignment="right"),
            "Night Var/Order": st.column_config.TextColumn("Var/Order", alignment="right"),
            "Night GMV": st.column_config.TextColumn("Night GMV", alignment="right"),
        },
    )

with cs2:
    total_active = int(freq_df["customer_count"].sum()) if not freq_df.empty else 0
    repeat_cust = int(freq_df[freq_df["night_order_count"] >= 2]["customer_count"].sum()) if not freq_df.empty else 0
    repeat_rate = (repeat_cust * 100.0 / max(total_active, 1)) if total_active else 0.0
    section("Night order frequency depth (8-week roll-up)", "Roll-up grain across 8 post-launch weeks; monthly cohorts not in schema")
    chart(
        make_night_frequency_bar(freq_df),
        takeaway=(
            f"Repeat depth is high at {repeat_rate:.1f}% ({count_ind(repeat_cust)} of {count_ind(total_active)} active night buyers placed 2+ orders)."
        ),
        height=280,
    )
    freq_tbl = pd.DataFrame(
        [
            {
                "Night Orders (8w)": f"{int(r['night_order_count'])}",
                "Customers": count_ind(int(r["customer_count"])),
                "Total Orders": count_ind(int(r["total_orders"])),
                "Total Var Contrib": inr(float(r["total_var_contrib"]), 0),
            }
            for _, r in freq_df.iterrows()
        ]
    )
    data_table(
        freq_tbl,
        column_config={
            "Night Orders (8w)": st.column_config.TextColumn("Night Orders (8w)", pinned=True, alignment="left"),
            "Customers": st.column_config.TextColumn("Customers", alignment="right"),
            "Total Orders": st.column_config.TextColumn("Total Orders", alignment="right"),
            "Total Var Contrib": st.column_config.TextColumn("Var Contrib", alignment="right"),
        },
        height=220,
    )

section("Basket economics trap & refund hypothesis test", "Promo stacking drives variable losses; delivery delays do not drive refunds")
d_col1, d_col2 = st.columns([1.2, 1.0], gap="medium")
with d_col1:
    st.caption(
        "Break-even at ₹0 delivery fee requires (GMV − Discount) >= ₹295.45; combining ₹0 delivery with NIGHT15 leaves 33.3% of baskets variable-negative."
    )
    basket_tbl = pd.DataFrame(
        [
            {
                "Delivery Fee": inr(float(r["delivery_fee"]), 0),
                "Promo Applied": "NIGHT15 / Promo" if bool(r["has_promo"]) else "No Promo",
                "Orders": count_ind(int(r["orders"])),
                "Neg Var Orders": count_ind(int(r["negative_var_orders"])),
                "Neg Var %": pct(float(r["negative_var_pct"]), 1),
                "Avg GMV": inr(float(r["avg_gmv"]), 2),
                "Avg Disc": inr(float(r["avg_discount"]), 2),
                "Var / Order": inr(float(r["avg_var_contrib"]), 2),
            }
            for _, r in basket_df.iterrows()
        ]
    )
    data_table(
        basket_tbl,
        column_config={
            "Delivery Fee": st.column_config.TextColumn("Fee", pinned=True, alignment="left"),
            "Promo Applied": st.column_config.TextColumn("Promo", alignment="left"),
            "Orders": st.column_config.TextColumn("Orders", alignment="right"),
            "Neg Var Orders": st.column_config.TextColumn("Neg Orders", alignment="right"),
            "Neg Var %": st.column_config.TextColumn("Neg %", alignment="right"),
            "Avg GMV": st.column_config.TextColumn("Avg GMV", alignment="right"),
            "Avg Disc": st.column_config.TextColumn("Avg Disc", alignment="right"),
            "Var / Order": st.column_config.TextColumn("Var/Order", alignment="right"),
        },
    )

with d_col2:
    st.caption(
        "Hypothesis test — Do late deliveries drive excess night refunds? No: delayed night orders show 4.4% refund orders vs 4.7% for on-time orders."
    )
    delay_tbl = pd.DataFrame(
        [
            {
                "Window": str(r["day_part"]),
                "SLA Status": "On Time" if bool(r["is_on_time"]) else "Delayed",
                "Orders": count_ind(int(r["orders"])),
                "Refunded Orders": count_ind(int(r["refunded_orders"])),
                "Refund Order %": pct(float(r["refund_order_pct"]), 1),
                "Refund GMV %": pct(float(r["refund_gmv_pct"]), 1),
            }
            for _, r in delay_ref_df.iterrows()
        ]
    )
    data_table(
        delay_tbl,
        column_config={
            "Window": st.column_config.TextColumn("Window", pinned=True, alignment="left"),
            "SLA Status": st.column_config.TextColumn("SLA Status", alignment="left"),
            "Orders": st.column_config.TextColumn("Orders", alignment="right"),
            "Refunded Orders": st.column_config.TextColumn("Refund Orders", alignment="right"),
            "Refund Order %": st.column_config.TextColumn("Refund Order %", alignment="right"),
            "Refund GMV %": st.column_config.TextColumn("Refund GMV %", alignment="right"),
        },
    )
