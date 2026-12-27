"""Module C: City Performance & Store-Night Fixed-Cost Utilization."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from streamlit_app.services.data_service import (
    load_city_daily_trends,
    load_city_scorecard,
    load_store_performance,
    resolve_warehouse_mode,
)
from ui.charts import COLORS, make_city_margin_bars, make_store_utilisation_quadrant_scatter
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
    title="City & Store Performance",
    subtitle="Diagnose store-night density shortfalls against fixed dark-store operating rent",
    status_label="Offline snapshot" if mode == "offline" else "Live · Neon PostgreSQL",
    status_tone="warn" if mode == "offline" else "pos",
    status_icon="wifi_off" if mode == "offline" else "database",
    secondary_label="16 Night Dark Stores · 4 Cities",
    secondary_tone="neutral",
    secondary_icon="building",
)

if "city_filter_nonce" not in st.session_state:
    st.session_state["city_filter_nonce"] = 0
nonce = st.session_state["city_filter_nonce"]

with state_loading("Loading city scorecard and store utilization..."):
    city_df = load_city_scorecard()

cities = sorted(city_df["city"].unique().tolist())

cb1, cb2 = st.columns([6.5, 1.2], gap="medium")
with cb1:
    pill_val = st.pills(
        "Focus city",
        options=["All Cities"] + cities,
        default="All Cities",
        key=f"city_pill_{nonce}",
    )
with cb2:
    st.write("")
    if st.button("Reset", key="city_reset_btn", width="stretch"):
        st.session_state["city_filter_nonce"] += 1
        st.rerun()

selected_city = pill_val or "All Cities"
city_arg = None if selected_city == "All Cities" else str(selected_city)

night_city = city_df[city_df["is_night"] == True]  # noqa: E712
day_city = city_df[city_df["is_night"] == False]  # noqa: E712

if city_arg:
    n_row = night_city[night_city["city"] == city_arg].iloc[0]
    d_row = day_city[day_city["city"] == city_arg].iloc[0]
    n_margin = (float(n_row["total_contribution"]) / float(n_row["net_revenue"]) * 100.0) if float(n_row["net_revenue"]) else 0.0
    kpi_row(
        [
            kpi_card(
                label=f"{city_arg} Night Orders (8w)",
                value=count_ind(int(n_row["delivered_orders"])),
                delta_text=f"• Day: {count_ind(int(d_row['delivered_orders']))} orders",
                tone="accent",
                meaning=f"AOV {inr(float(n_row['aov']), 2)} vs Day {inr(float(d_row['aov']), 2)}.",
            ),
            kpi_card(
                label=f"{city_arg} Night Net GMV",
                value=inr(float(n_row["net_gmv"]), compact=True),
                delta_text=f"• Day: {inr(float(d_row['net_gmv']), compact=True)}",
                tone="neutral",
                meaning=f"Net revenue {inr(float(n_row['net_revenue']), compact=True)} after 22% take rate + fees.",
            ),
            kpi_card(
                label=f"{city_arg} Night Contribution",
                value=inr(float(n_row["total_contribution"]), compact=True),
                delta_text=delta(float(n_row["contribution_per_order"]), kind="inr", basis="/order", decimals=2),
                tone="neg" if float(n_row["total_contribution"]) < 0 else "pos",
                meaning=f"Margin {pct(n_margin, 1)} after {inr(float(n_row['night_store_fixed_cost']), compact=True)} fixed rent.",
            ),
            kpi_card(
                label=f"{city_arg} Night SLA & Refunds",
                value=pct(float(n_row["on_time_pct"]), 1),
                delta_text=f"• Refund {pct(float(n_row['refund_rate_pct']), 1)} vs Day {pct(float(d_row['refund_rate_pct']), 1)}",
                tone="pos" if float(n_row["on_time_pct"]) >= 80 else "warn",
                meaning="Night 15-min SLA vs Day 10-min SLA.",
            ),
        ]
    )

# Row 1: City margin % horizontal bars beside compact sortable scorecard
col_cm, col_ct = st.columns([4.8, 7.2], gap="medium")
with col_cm:
    section("Night contribution margin by city", "Break-even line at 0% net margin")
    fig_margin = make_city_margin_bars(city_df, selected_city=city_arg)
    worst_city = night_city.sort_values("contribution_per_order").iloc[0]
    best_city = night_city.sort_values("contribution_per_order").iloc[-1]
    chart(
        fig_margin,
        takeaway=(
            f"{worst_city['city']} has the worst unit margin ({inr(float(worst_city['contribution_per_order']), 2)}/order); "
            f"{best_city['city']} sits closest to break-even ({inr(float(best_city['contribution_per_order']), 2)}/order)."
        ),
        height=290,
    )

with col_ct:
    section("City scorecard (since launch)", "8-week Night vs Day comparison")
    sc_src = city_df[city_df["city"] == city_arg].copy() if city_arg else city_df.copy()
    sc_src = sc_src.sort_values(["is_night", "total_contribution"], ascending=[False, True])
    sc_table = pd.DataFrame(
        [
            {
                "City": str(r["city"]),
                "Window": str(r["day_part"]),
                "Orders": count_ind(int(r["delivered_orders"])),
                "Net GMV": inr(float(r["net_gmv"]), compact=True),
                "Total Contrib": inr(float(r["total_contribution"]), 0),
                "Contrib / Order": inr(float(r["contribution_per_order"]), 2),
                "Margin %": pct(
                    (float(r["total_contribution"]) / float(r["net_revenue"]) * 100.0) if float(r["net_revenue"]) else 0.0,
                    1,
                ),
                "On-Time": pct(float(r["on_time_pct"]), 1),
            }
            for _, r in sc_src.iterrows()
        ]
    )
    data_table(
        sc_table,
        column_config={
            "City": st.column_config.TextColumn("City", pinned=True, alignment="left"),
            "Window": st.column_config.TextColumn("Window", alignment="left"),
            "Orders": st.column_config.TextColumn("Orders", alignment="right"),
            "Net GMV": st.column_config.TextColumn("Net GMV", alignment="right"),
            "Total Contrib": st.column_config.TextColumn("Total Contrib", alignment="right"),
            "Contrib / Order": st.column_config.TextColumn("Contrib / Order", alignment="right"),
            "Margin %": st.column_config.TextColumn("Margin %", alignment="right"),
            "On-Time": st.column_config.TextColumn("On-Time", alignment="right"),
        },
        height=290,
    )

# Row 2: Hero chart — Store utilisation vs unit contribution quadrants
with state_loading("Loading store utilization and break-even metrics..."):
    all_stores_df = load_store_performance(city=None)
    filtered_stores_df = load_store_performance(city=city_arg) if city_arg else all_stores_df

section("Store utilisation vs net contribution", "Hero quadrant view · Fleet break-even threshold 47.2 orders/night")
fig_quad = make_store_utilisation_quadrant_scatter(all_stores_df, selected_city=city_arg)
n_profitable = int((all_stores_df["net_contrib_per_order"] >= 0).sum())
chart(
    fig_quad,
    takeaway=(
        f"{len(all_stores_df) - n_profitable} of {len(all_stores_df)} dark stores remain in the Exit / Consolidate quadrant below "
        f"break-even density; only SBEN01 reaches net positive contribution (+₹637, 46.2 orders/night)."
    ),
    height=340,
    show_legend=True,
)

# Row 3: Underperforming stores (top 10 by rupee loss + gap to break-even)
section("Underperforming stores — top 10 by ₹ loss", "Ordered by highest net loss; shows daily gap to store break-even")
loss_stores = (
    filtered_stores_df[filtered_stores_df["total_contribution"] < 0]
    .sort_values("total_contribution", ascending=True)
    .head(10)
    .copy()
)
if loss_stores.empty:
    state_empty("No loss-making stores in current filter", "Selected city has zero net-loss dark stores.")
else:
    top10_tbl = pd.DataFrame(
        [
            {
                "Store": str(r["store_id"]),
                "City": str(r["city"]),
                "Orders / Night": f"{float(r['avg_orders_per_night']):.1f}",
                "BE / Night": f"{float(r['breakeven_orders_per_night']):.1f}",
                "Gap to BE / Night": f"+{max(float(r['breakeven_orders_per_night']) - float(r['avg_orders_per_night']), 0.0):.1f}",
                "Total Loss": inr(float(r["total_contribution"]), 0),
                "Net / Order": inr(float(r["net_contrib_per_order"]), 2),
                "On-Time": pct(float(r["on_time_pct"]), 1),
                "Flag": "Loss",
            }
            for _, r in loss_stores.iterrows()
        ]
    )
    data_table(
        top10_tbl,
        column_config={
            "Store": st.column_config.TextColumn("Store", pinned=True, width="small", alignment="left"),
            "City": st.column_config.TextColumn("City", width="small", alignment="left"),
            "Orders / Night": st.column_config.TextColumn("Orders/Nt", width="small", alignment="right"),
            "BE / Night": st.column_config.TextColumn("BE/Nt", width="small", alignment="right"),
            "Gap to BE / Night": st.column_config.TextColumn("Gap/Nt", width="small", alignment="right"),
            "Total Loss": st.column_config.TextColumn("Net Contrib", width="small", alignment="right"),
            "Net / Order": st.column_config.TextColumn("Net/Ord", width="small", alignment="right"),
            "On-Time": st.column_config.TextColumn("SLA %", width="small", alignment="right"),
            "Flag": st.column_config.TextColumn("Status", width="small", alignment="left"),
        },
    )

# Full store list & daily trajectory strictly behind expanders
with st.expander("Full 16-store night directory (search & filter)"):
    store_q = st.text_input("Search store ID or city", value="", key="city_full_store_search").strip().lower()
    full_src = filtered_stores_df.copy()
    if store_q:
        full_src = full_src[
            full_src["store_id"].str.lower().str.contains(store_q)
            | full_src["city"].str.lower().str.contains(store_q)
        ]
    if full_src.empty:
        st.info("No stores match the search string.")
    else:
        full_tbl = pd.DataFrame(
            [
                {
                    "Store": str(r["store_id"]),
                    "City": str(r["city"]),
                    "Nights": int(r["store_nights"]),
                    "Zero Nights": int(r["zero_order_store_nights"]),
                    "Night Orders": count_ind(int(r["total_night_orders"])),
                    "Orders / Night": f"{float(r['avg_orders_per_night']):.2f}",
                    "BE / Night": f"{float(r['breakeven_orders_per_night']):.1f}",
                    "Fixed Cost": inr(float(r["fixed_night_cost"]), 0),
                    "Net Contrib": inr(float(r["total_contribution"]), 2),
                    "Net / Order": inr(float(r["net_contrib_per_order"]), 2),
                    "Flag": "Healthy" if float(r["total_contribution"]) >= 0 else "Loss",
                }
                for _, r in full_src.sort_values("total_contribution").iterrows()
            ]
        )
        data_table(
            full_tbl,
            column_config={
                "Store": st.column_config.TextColumn("Store", pinned=True, alignment="left"),
                "City": st.column_config.TextColumn("City", alignment="left"),
                "Nights": st.column_config.NumberColumn("Nights", format="%d"),
                "Zero Nights": st.column_config.NumberColumn("Zero-Order Nights", format="%d"),
                "Night Orders": st.column_config.TextColumn("Night Orders", alignment="right"),
                "Orders / Night": st.column_config.TextColumn("Orders / Night", alignment="right"),
                "BE / Night": st.column_config.TextColumn("BE / Night", alignment="right"),
                "Fixed Cost": st.column_config.TextColumn("Fixed Cost", alignment="right"),
                "Net Contrib": st.column_config.TextColumn("Net Contrib", alignment="right"),
                "Net / Order": st.column_config.TextColumn("Net / Order", alignment="right"),
                "Flag": st.column_config.TextColumn("Status", alignment="left"),
            },
        )

with st.expander("Daily order & post-launch contribution trajectory"):
    trends_df = load_city_daily_trends(city=city_arg)
    t1, t2 = st.columns(2, gap="medium")
    with t1:
        fig_ord = px.line(
            trends_df,
            x="order_date_ist",
            y="delivered_orders",
            color="day_part",
            color_discrete_map={"Night": COLORS["accent"], "Day": COLORS["neutral_data"]},
            labels={"order_date_ist": "Date (IST)", "delivered_orders": "Daily Orders"},
        )
        chart(fig_ord, takeaway=f"Daily delivered order volume trend across {selected_city}.", height=280, show_legend=True)
    with t2:
        post_df = trends_df[trends_df["since_launch"] == True]  # noqa: E712
        fig_con = px.line(
            post_df,
            x="order_date_ist",
            y="total_contribution",
            color="day_part",
            color_discrete_map={"Night": COLORS["neg"], "Day": COLORS["pos"]},
            labels={"order_date_ist": "Date (IST)", "total_contribution": "Daily Contribution (₹)"},
        )
        chart(fig_con, takeaway=f"Post-launch daily Night vs Day contribution trajectory ({selected_city}).", height=280, show_legend=True)
