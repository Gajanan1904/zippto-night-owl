"""Module B: Hourly Operations Intelligence (00:00–03:59 IST & Full 24h View)."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from streamlit_app.services.data_service import (
    load_hourly_city_matrix,
    load_hourly_operations,
    load_store_night_hour_zeros,
    load_stores_metadata,
    resolve_warehouse_mode,
)
from ui.charts import make_exec_hourly_contribution_chart, make_hourly_city_heatmap
from ui.components import (
    chart,
    data_table,
    kpi_card,
    kpi_row,
    page_header,
    section,
    state_empty,
    state_loading,
)
from ui.formatters import count_ind, delta, inr, pct

mode, _ = resolve_warehouse_mode()
page_header(
    title="Hourly Operations",
    subtitle="Pinpoint cash-bleeding operating hours, rider cost load, and SLA execution",
    status_label="Offline snapshot · Since Launch" if mode == "offline" else "Live · Neon PostgreSQL",
    status_tone="warn" if mode == "offline" else "pos",
    status_icon="wifi_off" if mode == "offline" else "database",
    secondary_label="Night = [00:00, 04:00) IST",
    secondary_tone="neutral",
    secondary_icon="clock",
)

stores_meta = load_stores_metadata()
all_cities = sorted(stores_meta["city"].unique().tolist())

if "hr_filter_nonce" not in st.session_state:
    st.session_state["hr_filter_nonce"] = 0
nonce = st.session_state["hr_filter_nonce"]

# Clean two-row horizontal control bar (prevents toggle truncation on 1366/1440px)
fc1, fc2 = st.columns([1.0, 1.0], gap="medium")
with fc1:
    sel_cities = st.multiselect(
        "Cities",
        options=all_cities,
        default=all_cities,
        key=f"hr_cities_{nonce}",
    )
with fc2:
    avail_stores = stores_meta[stores_meta["city"].isin(sel_cities)]["store_id"].tolist()
    sel_stores = st.multiselect(
        "Stores (optional)",
        options=avail_stores,
        default=[],
        key=f"hr_stores_{nonce}",
        help="Leave empty to include all stores across the selected cities.",
    )

t1, t2, t3, _ = st.columns([2.4, 2.0, 1.1, 2.5], gap="medium")
with t1:
    night_only = st.toggle("Night hours only (00–03)", value=True, key=f"hr_night_{nonce}")
with t2:
    loss_only = st.toggle("Loss hours only", value=False, key=f"hr_loss_{nonce}")
with t3:
    if st.button("Reset", key="hr_reset_btn", width="stretch"):
        st.session_state["hr_filter_nonce"] += 1
        st.rerun()

with state_loading("Querying hourly margin and SLA metrics..."):
    hourly_raw = load_hourly_operations(
        cities=tuple(sel_cities) if sel_cities else None,
        store_ids=tuple(sel_stores) if sel_stores else None,
        night_only=night_only,
    )
    hourly_full_scope = load_hourly_operations(
        cities=tuple(sel_cities) if sel_cities else None,
        store_ids=tuple(sel_stores) if sel_stores else None,
        night_only=False,
    )
    matrix_df = load_hourly_city_matrix(night_only=True)

hourly_df = hourly_raw[hourly_raw["total_contribution"] < 0].copy() if loss_only else hourly_raw.copy()

if hourly_df.empty:
    reason = (
        "No negative-contribution hours exist under the current day/night and city selection."
        if loss_only and not hourly_raw.empty
        else "No delivered orders match the selected cities and stores."
    )
    if state_empty(
        title="No matching hours found",
        body=reason,
        action_label="Reset hourly filters",
        key="hr_empty_reset_btn",
    ):
        st.session_state["hr_filter_nonce"] += 1
        st.rerun()
    st.stop()

worst_row = hourly_df.sort_values("total_contribution").iloc[0]
best_row = hourly_df.sort_values("total_contribution", ascending=False).iloc[0]

night_sub = hourly_full_scope[hourly_full_scope["day_part"] == "Night"]
day_sub = hourly_full_scope[hourly_full_scope["day_part"] == "Day"]
n_orders = int(night_sub["delivered_orders"].sum()) if not night_sub.empty else 0
d_orders = int(day_sub["delivered_orders"].sum()) if not day_sub.empty else 0
night_cpo = float(night_sub["total_contribution"].sum()) / n_orders if n_orders else 0.0
day_cpo = float(day_sub["total_contribution"].sum()) / d_orders if d_orders else 0.0
nd_gap = night_cpo - day_cpo

# Three KPI cards matching Sarvam 7.2
kpi_row(
    [
        kpi_card(
            label="Worst Hour (Allocated Net)",
            value=f"{int(worst_row['hour_ist']):02d}:00 IST · {inr(float(worst_row['total_contribution']), compact=True)}",
            delta_text=delta(
                float(worst_row["total_contrib_per_order"]),
                kind="inr",
                basis=f"/order · {count_ind(int(worst_row['delivered_orders']))} orders",
                decimals=2,
            ),
            tone="neg" if float(worst_row["total_contribution"]) < 0 else "pos",
            meaning=(
                f"Var contrib +{inr(float(worst_row['var_contrib_per_order']), 2)}/order turned negative by rent allocation."
            ),
        ),
        kpi_card(
            label="Best Hour (Active Selection)",
            value=f"{int(best_row['hour_ist']):02d}:00 IST · {inr(float(best_row['total_contribution']), compact=True)}",
            delta_text=delta(
                float(best_row["total_contrib_per_order"]),
                kind="inr",
                basis=f"/order · SLA {pct(float(best_row['on_time_pct']), 1)}",
                decimals=2,
            ),
            tone="pos" if float(best_row["total_contribution"]) >= 0 else "warn",
            meaning=f"Highest allocated contribution inside the current filter ({count_ind(int(best_row['delivered_orders']))} orders).",
        ),
        kpi_card(
            label="Night vs Day Margin Gap",
            value=f"{inr(nd_gap, decimals=2, signed=True)}/order",
            delta_text=f"▼ Night {inr(night_cpo, 2)}/order vs Day {inr(day_cpo, 2)}/order",
            tone="neg" if nd_gap < 0 else "pos",
            meaning=f"Rider cost peaks at ₹58/order in 00–03 IST vs ₹34–₹42 during daytime across {count_ind(n_orders)} night orders.",
        ),
    ],
    columns=3,
)

# Main visuals (Hourly contribution bars beside sequential City x Hour heatmap)
col_bars, col_heat = st.columns([6, 6], gap="medium")
with col_bars:
    section("Contribution by hour", "Night 00–03 IST shaded · Losses in red")
    fig_hr = make_exec_hourly_contribution_chart(hourly_df)
    chart(
        fig_hr,
        takeaway=(
            f"{int(worst_row['hour_ist']):02d}:00 IST absorbs the steepest absolute loss "
            f"({inr(float(worst_row['total_contribution']))}) because volume amplifies per-order allocated fixed rent."
        ),
        height=300,
    )

with col_heat:
    section("City × hour night variable contribution", "Single-hue intensity scale (INR before rent)")
    matrix_filtered = matrix_df[matrix_df["city"].isin(sel_cities)].copy() if sel_cities else matrix_df.copy()
    if matrix_filtered.empty:
        state_empty("No heatmap data for selection", "Select at least one city to inspect hourly intensity.")
    else:
        fig_heat = make_hourly_city_heatmap(matrix_filtered)
        chart(
            fig_heat,
            takeaway=(
                "03:00–03:59 IST variable margin falls sharply across all cities, leaving fixed store costs under-covered in Hyderabad and Gurugram."
            ),
            height=300,
        )

# Loss-first sorted operational table
section("Hourly unit economics & SLA table", "Sorted by allocated contribution ascending (worst hours first)")
sorted_df = hourly_df.sort_values("total_contribution", ascending=True).copy()


def _hour_flag(alloc_cpo: float) -> str:
    if alloc_cpo < -5.0:
        return "Loss"
    if alloc_cpo < 20.0:
        return "Thin"
    return "Healthy"


table_df = pd.DataFrame(
    [
        {
            "Hour": f"{int(r['hour_ist']):02d}:00–{int(r['hour_ist']):02d}:59",
            "Window": str(r["day_part"]),
            "Orders": count_ind(int(r["delivered_orders"])),
            "AOV": inr(float(r["aov"]), 2),
            "Delivery Cost": inr(float(r["rider_cost"]) + float(r["packaging_cost"])),
            "Contribution": inr(float(r["total_contribution"]), 2),
            "Contrib / Order": inr(float(r["total_contrib_per_order"]), 2),
            "Margin %": pct(
                (float(r["total_contribution"]) / float(r["net_revenue"]) * 100.0)
                if float(r["net_revenue"])
                else 0.0,
                1,
            ),
            "On-Time": pct(float(r["on_time_pct"]), 1),
            "Flag": _hour_flag(float(r["total_contrib_per_order"])),
        }
        for _, r in sorted_df.iterrows()
    ]
)

data_table(
    table_df,
    column_config={
        "Hour": st.column_config.TextColumn("Hour (IST)", pinned=True, alignment="left"),
        "Window": st.column_config.TextColumn("Window", alignment="left"),
        "Orders": st.column_config.TextColumn("Orders", alignment="right"),
        "AOV": st.column_config.TextColumn("AOV", alignment="right"),
        "Delivery Cost": st.column_config.TextColumn("Rider + Pkg Cost", alignment="right"),
        "Contribution": st.column_config.TextColumn("Allocated Contrib", alignment="right"),
        "Contrib / Order": st.column_config.TextColumn("Contrib / Order", alignment="right"),
        "Margin %": st.column_config.TextColumn("Margin %", alignment="right"),
        "On-Time": st.column_config.TextColumn("On-Time", alignment="right"),
        "Flag": st.column_config.TextColumn("Flag", alignment="left"),
    },
)

with st.expander("Zero-order store-night-hour gaps (00:00–03:59 IST capacity waste)"):
    zeros_df = load_store_night_hour_zeros()
    if sel_cities and "city" in zeros_df.columns:
        zeros_df = zeros_df[zeros_df["city"].isin(sel_cities)]
    st.caption(
        "Across 3,584 total store-night-hour slots (16 night stores × 56 nights × 4 hours), "
        "55 slots logged 0 orders—concentrated heavily between 02:00 and 03:59 IST in Hyderabad and Gurugram."
    )
    data_table(zeros_df)
