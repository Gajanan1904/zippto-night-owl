"""Responsive Plotly chart builders with accessible high-contrast styling."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

PALETTE = {
    "night": "#38BDF8",
    "day": "#94A3B8",
    "positive": "#10B981",
    "negative": "#EF4444",
    "warning": "#F59E0B",
    "accent": "#818CF8",
}


def apply_clean_layout(fig: go.Figure, title: str, height: int = 400) -> go.Figure:
    """Apply consistent readable styling across desktop, tablet, and mobile viewports."""
    fig.update_layout(
        title=dict(text=title, font=dict(size=15), x=0.0, xanchor="left", y=0.97, yanchor="top"),
        height=height,
        margin=dict(l=16, r=16, t=56, b=64),
        legend=dict(
            orientation="h",
            yanchor="top",
            y=-0.22,
            xanchor="left",
            x=0.0,
            title_text="",
        ),
        hovermode="x unified",
    )
    fig.update_xaxes(automargin=True)
    fig.update_yaxes(automargin=True)
    return fig


def make_waterfall_chart(waterfall_df: pd.DataFrame, day_part: str) -> go.Figure:
    """Build unit economics contribution waterfall for Night or Day."""
    sub = waterfall_df[waterfall_df["day_part"] == day_part].sort_values("component_order")
    short_labels = {
        "Goods Margin (22% of GMV - Discount)": "Goods Margin",
        "Delivery Fee Revenue": "Delivery Fees",
        "Rider Payout Cost": "Rider Cost",
        "Packaging Cost": "Packaging",
        "Night Store Fixed Cost": "Store Fixed",
        "Total Contribution": "Net Contrib",
    }
    x_labels = [short_labels.get(str(n), str(n)) for n in sub["component_name"]]
    measures = [
        "relative" if name != "Total Contribution" else "total"
        for name in sub["component_name"]
    ]
    fig = go.Figure(
        go.Waterfall(
            orientation="v",
            measure=measures,
            x=x_labels,
            y=sub["amount_inr"],
            text=[
                f"-₹{abs(v) / 1000:,.0f}k"
                if v <= -1000
                else (
                    f"₹{v / 1000:,.0f}k"
                    if v >= 1000
                    else (f"-₹{abs(v):,.0f}" if v < 0 else f"₹{v:,.0f}")
                )
                for v in sub["amount_inr"]
            ],
            textposition="outside",
            increasing=dict(marker=dict(color=PALETTE["positive"])),
            decreasing=dict(marker=dict(color=PALETTE["negative"])),
            totals=dict(
                marker=dict(
                    color=PALETTE["negative"]
                    if float(sub.iloc[-1]["amount_inr"]) < 0
                    else PALETTE["positive"]
                )
            ),
        )
    )
    fig.update_yaxes(title_text="Amount (₹)")
    return apply_clean_layout(fig, f"{day_part} Contribution Waterfall (Since Launch)", height=410)


def make_city_comparison_chart(city_df: pd.DataFrame) -> go.Figure:
    """Compare Night contribution per order across cities."""
    night = city_df[city_df["is_night"] == True].sort_values("contribution_per_order")  # noqa: E712
    colors = [
        PALETTE["negative"] if v < 0 else PALETTE["positive"]
        for v in night["contribution_per_order"]
    ]
    fig = go.Figure(
        go.Bar(
            x=night["city"],
            y=night["contribution_per_order"],
            marker_color=colors,
            text=[f"-₹{abs(v):,.2f}" if v < 0 else f"₹{v:,.2f}" for v in night["contribution_per_order"]],
            textposition="outside",
            showlegend=False,
        )
    )
    fig.add_hline(y=0, line_dash="dash", line_color="#64748B")
    fig.update_yaxes(title_text="Contribution / Order (₹)")
    return apply_clean_layout(fig, "Night Contribution Margin per Order by City", height=410)


def make_hourly_heatmap(matrix_df: pd.DataFrame) -> go.Figure:
    """Create city × IST hour heatmap of variable contribution."""
    piv = matrix_df.pivot(index="city", columns="hour_ist", values="variable_contribution")
    fig = px.imshow(
        piv,
        text_auto=",.0f",
        color_continuous_scale="Tealgrn",
        aspect="auto",
        labels=dict(x="Hour (IST)", y="City", color="Var. Contrib (₹)"),
    )
    fig.update_xaxes(dtick=1)
    return apply_clean_layout(fig, "City × Hour Night Variable Contribution Heatmap (₹)", height=380)


def make_store_breakeven_chart(store_df: pd.DataFrame) -> go.Figure:
    """Scatter actual orders/night vs net contribution per order by store."""
    fig = px.scatter(
        store_df,
        x="avg_orders_per_night",
        y="net_contrib_per_order",
        color="city",
        size="total_night_orders",
        hover_name="store_id",
        hover_data=["total_contribution", "breakeven_orders_per_night", "on_time_pct"],
        labels={
            "avg_orders_per_night": "Observed Avg Orders / Store-Night",
            "net_contrib_per_order": "Net Contribution / Order (₹)",
        },
    )
    fig.add_hline(y=0, line_dash="dash", line_color="#64748B")
    fig.add_vline(
        x=47.2,
        line_dash="dot",
        line_color=PALETTE["warning"],
        annotation_text="47.2 Break-even",
        annotation_position="top right",
    )
    return apply_clean_layout(fig, "Store-Night Scale vs Net Contribution per Order", height=420)
