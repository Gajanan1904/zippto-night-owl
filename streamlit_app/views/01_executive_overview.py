"""Module A: Executive Overview & Twelve Mandatory Business Questions."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from config.settings import get_settings
from streamlit_app.services.data_service import (
    load_city_scorecard,
    load_executive_kpis,
    load_hourly_operations,
    load_mandatory_questions,
    load_recommendations,
    load_waterfall_data,
    resolve_warehouse_mode,
)
from ui.charts import (
    make_exec_city_rank_chart,
    make_exec_hourly_contribution_chart,
    make_exec_waterfall_chart,
)
from ui.components import (
    chart,
    data_table,
    kpi_card,
    kpi_row,
    page_header,
    problem_callout,
    recommendation_card,
    section,
    state_loading,
)
from ui.formatters import count_ind, delta, inr, pct

mode, _ = resolve_warehouse_mode()
page_header(
    title="Executive Overview",
    subtitle="Where night operations earn margin and where fixed store costs erode profitability",
    status_label="Offline snapshot · Weeks 9–16" if mode == "offline" else "Live · Neon PostgreSQL",
    status_tone="warn" if mode == "offline" else "pos",
    status_icon="wifi_off" if mode == "offline" else "database",
    secondary_label="Since Launch (8w · 56 nights)",
    secondary_tone="neutral",
    secondary_icon="clock",
)

with state_loading("Loading executive KPIs and unit economics..."):
    kpis_df = load_executive_kpis()
    waterfall_df = load_waterfall_data()
    city_df = load_city_scorecard()
    hourly_all_df = load_hourly_operations(night_only=False)
    mq_list = load_mandatory_questions()
    recs = load_recommendations()

night_row = kpis_df[kpis_df["day_part"] == "Night"].iloc[0]
day_row = kpis_df[kpis_df["day_part"] == "Day"].iloc[0]

q1_val = int(mq_list[0].data.iloc[0]["total_delivered_orders"])
q3_share = float(mq_list[2].data.iloc[0]["night_order_share_pct"])
q8_repeat = float(mq_list[7].data.iloc[0]["night_repeat_rate_pct"])

night_orders = int(night_row["delivered_orders"])
day_orders = int(day_row["delivered_orders"])
launch_total_orders = night_orders + day_orders
night_net_contrib = float(night_row["total_contribution"])
night_cpo = float(night_row["contribution_per_order"])
day_cpo = float(day_row["contribution_per_order"])
night_var_contrib = float(night_row["variable_contribution"])
night_fixed_cost = float(night_row["night_store_fixed_cost"])
night_net_rev = float(night_row["net_revenue"])
day_net_rev = float(day_row["net_revenue"])
night_margin_pct = (night_net_contrib / night_net_rev) * 100.0 if night_net_rev else 0.0
day_margin_pct = (float(day_row["total_contribution"]) / day_net_rev) * 100.0 if day_net_rev else 0.0
var_margin_pct = (night_var_contrib / night_net_rev) * 100.0 if night_net_rev else 0.0

loss_hours_df = hourly_all_df[hourly_all_df["total_contribution"] < 0]
night_hours_df = hourly_all_df[hourly_all_df["day_part"] == "Night"]
loss_hours_total = float(loss_hours_df["total_contribution"].sum()) if not loss_hours_df.empty else 0.0
worst_hour_row = hourly_all_df.sort_values("total_contribution").iloc[0]
worst_hour_share = (
    abs(float(worst_hour_row["total_contribution"])) / abs(loss_hours_total) * 100.0
    if loss_hours_total
    else 0.0
)

night_cities = city_df[city_df["is_night"] == True].sort_values("contribution_per_order")  # noqa: E712
worst_city_row = night_cities.iloc[0]
hyd_gur = night_cities[night_cities["city"].isin(["Hyderabad", "Gurugram"])]
hyd_gur_share = (
    abs(float(hyd_gur["total_contribution"].sum())) / abs(night_net_contrib) * 100.0
    if night_net_contrib
    else 0.0
)

# Row 1: Four core KPI cards (every number carries a comparison delta and meaning line)
kpi_row(
    [
        kpi_card(
            label="Net Night Contribution (8w)",
            value=inr(night_net_contrib, compact=True),
            delta_text=delta(night_cpo, kind="inr", basis=f"/order vs Day {inr(day_cpo, 2, signed=True)}", decimals=2),
            tone="neg" if night_net_contrib < 0 else "pos",
            meaning=f"Full {inr(night_net_contrib)}; {inr(night_var_contrib, compact=True)} variable margin offset by {inr(night_fixed_cost, compact=True)} store rent.",
            help_text="22% x (GMV - Discount) + Delivery Fees - Rider - Packaging - Night Store Rent",
        ),
        kpi_card(
            label="Night Contribution Margin",
            value=pct(night_margin_pct, decimals=1),
            delta_text=delta(night_margin_pct - day_margin_pct, kind="pp", basis=f"vs Day {pct(day_margin_pct, 1)}", decimals=1),
            tone="neg" if night_margin_pct < 0 else "pos",
            meaning=f"Variable margin before rent is healthy at +{pct(var_margin_pct, 1)} of net revenue.",
            help_text="Total Contribution / Net Revenue",
        ),
        kpi_card(
            label="Night Delivered Orders (8w)",
            value=count_ind(night_orders),
            delta_text=f"• {pct(q3_share, 1)} share of {count_ind(launch_total_orders)} launch ({count_ind(q1_val)} 16w)",
            tone="accent",
            meaning=f"On-time SLA {pct(float(night_row['on_time_pct']), 1)} (15m) · Refund {pct(float(night_row['refund_rate_pct']), 1)} · Repeat {pct(q8_repeat, 1)}.",
        ),
        kpi_card(
            label="Night Loss Exposure",
            value=inr(loss_hours_total, compact=True),
            delta_text=f"▼ {len(loss_hours_df)} of {len(hourly_all_df)} active hours net negative (00–03 IST)",
            tone="neg",
            meaning=f"Zero day hours lose money; {int(worst_hour_row['hour_ist']):02d}:00 IST drives {pct(worst_hour_share, 1)} of night loss.",
        ),
    ]
)

# Row 2: One auto-composed problem statement strictly from verified figures
problem_callout(
    eyebrow="Core Financial Diagnosis",
    sentence=(
        f"{len(loss_hours_df)} of {len(hourly_all_df)} operating hours lose cash—all concentrated in 00:00–03:59 IST "
        f"({inr(loss_hours_total)} total loss, {inr(night_cpo, 2)}/order); {worst_city_row['city']} "
        f"({inr(float(worst_city_row['contribution_per_order']), 2)}/order) and Gurugram together drive "
        f"{pct(hyd_gur_share, 1)} of night losses due to fixed store rent spread over low order density."
    ),
)

# Row 3 (8 / 4): Hourly Contribution Bars vs Top 3 CFO Actions
col_h, col_act = st.columns([8, 4], gap="medium")
with col_h:
    section("Allocated contribution by hour", "Night 00–03 IST shaded · Loss hours in red")
    fig_hr = make_exec_hourly_contribution_chart(hourly_all_df)
    chart(
        fig_hr,
        takeaway=(
            f"All {len(night_hours_df)} night hours lose money on an allocated basis, led by "
            f"{int(worst_hour_row['hour_ist']):02d}:00 IST ({inr(float(worst_hour_row['total_contribution']), compact=True)}) "
            f"because fixed store rent exceeds contribution before day hours open."
        ),
        height=300,
    )

with col_act:
    section("Top three actions", "Ranked by P0 urgency")
    for idx, rec in enumerate(recs[:3]):
        recommendation_card(
            priority=rec.priority,
            title=rec.title,
            target_scope=rec.target_scope,
            impact_basis=rec.expected_impact_basis,
            tone="neg" if idx < 2 else "warn",
        )
    st.page_link(
        "views/06_recommendations.py",
        label="Open all 5 recommendations & audit",
        icon=":material/arrow_forward:",
    )

# Row 4 (8 / 4): Gross-to-Net Waterfall Bridge vs City Ranking (4 cities)
col_w, col_city = st.columns([8, 4], gap="medium")
with col_w:
    section("Night unit economics bridge", "8-week post-launch flow (INR)")
    fig_wf = make_exec_waterfall_chart(waterfall_df, day_part="Night")
    chart(
        fig_wf,
        takeaway=(
            f"Unit variable economics generate +{inr(night_var_contrib, compact=True)} before "
            f"{inr(night_fixed_cost, compact=True)} of dark-store night rent flips net contribution to {inr(night_net_contrib, compact=True)}."
        ),
        height=300,
    )

with col_city:
    section("City night ranking (all 4 cities)", "Worst per-order highlighted")
    fig_city = make_exec_city_rank_chart(city_df)
    chart(
        fig_city,
        takeaway=(
            f"{worst_city_row['city']} ({inr(float(worst_city_row['contribution_per_order']), 2)}/order) "
            f"is worst per order; Bengaluru ({inr(float(night_cities.iloc[-1]['contribution_per_order']), 2)}/order) sits nearest break-even."
        ),
        height=300,
    )

# Row 5: Standardized Night vs Day Summary Table & Reconciled Q1-Q12 Drawer
section("Night vs day unit economics ledger", "Full Indian-grouped INR amounts (since launch)")
summary_table = pd.DataFrame(
    [
        {
            "Window": str(r["day_part"]),
            "Orders": count_ind(int(r["delivered_orders"])),
            "Net GMV": inr(float(r["net_gmv"])),
            "Net Revenue": inr(float(r["net_revenue"])),
            "Rider + Pkg": inr(float(r["rider_cost"]) + float(r["packaging_cost"])),
            "Var Contrib": inr(float(r["variable_contribution"])),
            "Fixed Store": inr(float(r["night_store_fixed_cost"])),
            "Total Contrib": inr(float(r["total_contribution"]), decimals=2),
            "Contrib / Order": inr(float(r["contribution_per_order"]), decimals=2),
            "On-Time": pct(float(r["on_time_pct"]), 1),
            "Refund": pct(float(r["refund_rate_pct"]), 1),
        }
        for _, r in kpis_df.iterrows()
    ]
)
data_table(
    summary_table,
    column_config={
        "Window": st.column_config.TextColumn("Window", pinned=True, alignment="left"),
        "Orders": st.column_config.TextColumn("Orders", alignment="right"),
        "Net GMV": st.column_config.TextColumn("Net GMV", alignment="right"),
        "Net Revenue": st.column_config.TextColumn("Net Revenue", alignment="right"),
        "Rider + Pkg": st.column_config.TextColumn("Rider + Pkg", alignment="right"),
        "Var Contrib": st.column_config.TextColumn("Var Contrib", alignment="right"),
        "Fixed Store": st.column_config.TextColumn("Fixed Store", alignment="right"),
        "Total Contrib": st.column_config.TextColumn("Total Contrib", alignment="right"),
        "Contrib / Order": st.column_config.TextColumn("Contrib / Order", alignment="right"),
        "On-Time": st.column_config.TextColumn("On-Time", alignment="right"),
        "Refund": st.column_config.TextColumn("Refund", alignment="right"),
    },
)

section("Twelve mandatory business questions", "Reconciled SQL & Parquet audit ledger")
settings = get_settings()
parquet_present = (settings.gold_data_dir / "order_profitability").exists()
mq_rows = pd.DataFrame(
    [
        {
            "ID": mq.question_id,
            "Business Question": mq.title,
            "Verified Result": mq.result_summary,
            "Validation": (
                "Offline Snapshot"
                if mode == "offline"
                else ("Spark + PG" if mq.spark_reconciled else ("PG Live" if not parquet_present else "Check"))
            ),
            "Basis": mq.validation_note,
        }
        for mq in mq_list
    ]
)
data_table(
    mq_rows,
    column_config={
        "ID": st.column_config.TextColumn("ID", pinned=True, width="small"),
        "Business Question": st.column_config.TextColumn("Question", width="medium"),
        "Verified Result": st.column_config.TextColumn("Verified Result", width="medium"),
        "Validation": st.column_config.TextColumn("Status", width="small"),
        "Basis": st.column_config.TextColumn("Validation Note", width="large"),
    },
)

with st.expander("Inspect underlying Q1–Q12 query outputs & gross fee breakdown"):
    detail_tabs = st.tabs(["Q1–Q12 Query Table", "Gross GMV & Discounts"])
    with detail_tabs[0]:
        q_labels = [f"{m.question_id}: {m.title}" for m in mq_list]
        chosen_q = st.selectbox("Select question", options=q_labels, key="exec_q_detail")
        chosen_idx = q_labels.index(chosen_q)
        data_table(mq_list[chosen_idx].data)
    with detail_tabs[1]:
        gross_tbl = pd.DataFrame(
            [
                {
                    "Window": str(r["day_part"]),
                    "Gross GMV": inr(float(r["gross_gmv"]), 2),
                    "Refunded GMV": inr(float(r["refunded_gmv"]), 2),
                    "Discounts": inr(float(r["total_discounts"]), 2),
                    "Delivery Fees": inr(float(r["total_delivery_fees"]), 2),
                    "22% Margin Revenue": inr(float(r["gross_margin_revenue"]), 2),
                }
                for _, r in kpis_df.iterrows()
            ]
        )
        data_table(
            gross_tbl,
            column_config={c: st.column_config.TextColumn(c, pinned=(c == "Window"), alignment="left" if c == "Window" else "right") for c in gross_tbl.columns},
        )
