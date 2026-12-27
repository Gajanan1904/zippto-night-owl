"""Shared Plotly template and standardized dark-mode chart builders for NIGHT OWL."""

from __future__ import annotations

from typing import Any

import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio

from ui.formatters import inr
from ui.tokens import COLORS, TYPOGRAPHY

PLOTLY_CONFIG: dict[str, Any] = {"displayModeBar": False, "responsive": True}
SERIES_COLORWAY: list[str] = [
    COLORS["accent"],
    COLORS["neutral_data"],
    COLORS["ai"],
    COLORS["warn"],
]

_TEMPLATE_REGISTERED = False


def ensure_plotly_template() -> str:
    """Register the single canonical NIGHT OWL Plotly template once per process."""
    global _TEMPLATE_REGISTERED
    if not _TEMPLATE_REGISTERED:
        template = go.layout.Template(
            layout=go.Layout(
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                font=dict(
                    family=str(TYPOGRAPHY["font_family"]),
                    size=12,
                    color=COLORS["text_secondary"],
                ),
                colorway=SERIES_COLORWAY,
                hovermode="x unified",
                hoverlabel=dict(
                    bgcolor=COLORS["bg_surface"],
                    bordercolor=COLORS["border_subtle"],
                    font=dict(color=COLORS["text_primary"], size=12),
                ),
                xaxis=dict(
                    showgrid=False,
                    showline=False,
                    zeroline=False,
                    tickfont=dict(size=11, color=COLORS["text_secondary"]),
                    title=dict(font=dict(size=12, color=COLORS["text_secondary"])),
                    automargin=True,
                ),
                yaxis=dict(
                    showgrid=True,
                    gridcolor=COLORS["grid_horiz"],
                    gridwidth=1,
                    showline=False,
                    zeroline=True,
                    zerolinecolor=COLORS["border_strong"],
                    zerolinewidth=1,
                    tickfont=dict(size=11, color=COLORS["text_secondary"]),
                    title=dict(font=dict(size=12, color=COLORS["text_secondary"])),
                    automargin=True,
                ),
                legend=dict(
                    orientation="h",
                    yanchor="bottom",
                    y=1.02,
                    xanchor="right",
                    x=1.0,
                    bgcolor="rgba(0,0,0,0)",
                    font=dict(size=11, color=COLORS["text_secondary"]),
                    title_text="",
                ),
            )
        )
        pio.templates["night_owl"] = template
        pio.templates.default = "night_owl"
        _TEMPLATE_REGISTERED = True
    return "night_owl"


def prepare_figure(
    fig: go.Figure,
    height: int = 300,
    show_legend: bool | None = None,
) -> go.Figure:
    """Apply canonical NIGHT OWL template, margins, legend rules, and title-free layout."""
    ensure_plotly_template()
    single_trace = len(fig.data) <= 1
    legend_flag = (not single_trace) if show_legend is None else bool(show_legend)

    fig.update_layout(
        template="night_owl",
        title=None,
        height=height,
        margin=dict(l=8, r=8, t=8, b=8),
        showlegend=legend_flag,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
    )
    return fig


def make_exec_hourly_contribution_chart(hourly_all_df: pd.DataFrame) -> go.Figure:
    """Bar chart of allocated contribution across hours, shading Night [00, 04) IST and highlighting losses."""
    ensure_plotly_template()
    df = hourly_all_df.sort_values("hour_ist").copy()
    colors = [
        COLORS["neg"] if float(v) < 0 else COLORS["bar_muted"]
        for v in df["total_contribution"]
    ]
    fig = go.Figure(
        go.Bar(
            x=df["hour_ist"],
            y=df["total_contribution"],
            marker_color=colors,
            name="Allocated Contribution",
            customdata=[
                [int(o), inr(float(vc), 0), str(dp)]
                for o, vc, dp in zip(df["delivered_orders"], df["variable_contribution"], df["day_part"])
            ],
            hovertemplate=(
                "<b>%{x:02d}:00 IST</b> (%{customdata[2]})<br>"
                "Allocated Contrib: ₹%{y:,.0f}<br>"
                "Orders: %{customdata[0]:,}<br>"
                "Var. Contrib: %{customdata[1]}<extra></extra>"
            ),
        )
    )
    fig.add_vrect(
        x0=-0.5,
        x1=3.5,
        fillcolor="rgba(59, 130, 246, 0.08)",
        line_width=0,
        annotation_text="Night Window (00–03 IST)",
        annotation_position="top left",
        annotation_font=dict(size=11, color=COLORS["text_secondary"]),
    )
    fig.update_xaxes(title_text="Hour of Day (IST)", dtick=1 if len(df) <= 6 else 2)
    fig.update_yaxes(title_text="Allocated Contribution (₹)")
    return prepare_figure(fig, height=300, show_legend=False)


def make_exec_waterfall_chart(waterfall_df: pd.DataFrame, day_part: str = "Night") -> go.Figure:
    """Gross-to-net unit economics waterfall bridge using semantic pos/neg tokens."""
    ensure_plotly_template()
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
    total_val = float(sub.iloc[-1]["amount_inr"]) if not sub.empty else 0.0
    fig = go.Figure(
        go.Waterfall(
            orientation="v",
            measure=measures,
            x=x_labels,
            y=sub["amount_inr"],
            text=[inr(float(v), compact=True) for v in sub["amount_inr"]],
            textposition="outside",
            textfont=dict(size=11, color=COLORS["text_secondary"]),
            increasing=dict(marker=dict(color=COLORS["pos"])),
            decreasing=dict(marker=dict(color=COLORS["neg"])),
            totals=dict(marker=dict(color=COLORS["neg"] if total_val < 0 else COLORS["pos"])),
            connector=dict(line=dict(color=COLORS["border_strong"], width=1)),
        )
    )
    fig.update_yaxes(title_text="Amount (₹)")
    return prepare_figure(fig, height=300, show_legend=False)


def make_exec_city_rank_chart(city_df: pd.DataFrame) -> go.Figure:
    """Horizontal bar ranking all 4 cities by Night contribution per order with worst city highlighted."""
    ensure_plotly_template()
    night = city_df[city_df["is_night"] == True].sort_values("contribution_per_order", ascending=True)  # noqa: E712
    worst_city = str(night.iloc[0]["city"]) if not night.empty else ""
    colors = [
        COLORS["neg"] if str(c) == worst_city else COLORS["bar_muted"]
        for c in night["city"]
    ]
    fig = go.Figure(
        go.Bar(
            orientation="h",
            y=night["city"],
            x=night["contribution_per_order"],
            marker_color=colors,
            text=[inr(float(v), decimals=2) for v in night["contribution_per_order"]],
            textposition="outside",
            textfont=dict(size=11, color=COLORS["text_primary"]),
            customdata=[[int(o), inr(float(tc), compact=True)] for o, tc in zip(night["delivered_orders"], night["total_contribution"])],
            hovertemplate=(
                "<b>%{y} (Night)</b><br>"
                "Contrib / Order: ₹%{x:,.2f}<br>"
                "Total Contrib: %{customdata[1]}<br>"
                "Orders: %{customdata[0]:,}<extra></extra>"
            ),
        )
    )
    fig.update_xaxes(title_text="Night Contrib / Order (₹)", range=[min(float(night["contribution_per_order"].min()) * 1.32, -65), 8])
    fig.update_yaxes(showgrid=False)
    return prepare_figure(fig, height=300, show_legend=False)


def make_hourly_city_heatmap(matrix_df: pd.DataFrame) -> go.Figure:
    """Single-hue sequential heatmap of City × IST Hour Night variable contribution (zero rainbow)."""
    ensure_plotly_template()
    piv = matrix_df.pivot(index="city", columns="hour_ist", values="variable_contribution").fillna(0.0)
    z_vals = piv.values.tolist()
    text_vals = [[inr(float(v), compact=True) for v in row] for row in z_vals]
    x_labels = [f"{int(h):02d}:00" for h in piv.columns]
    y_labels = [str(c) for c in piv.index]

    fig = go.Figure(
        go.Heatmap(
            z=z_vals,
            x=x_labels,
            y=y_labels,
            text=text_vals,
            texttemplate="%{text}",
            textfont=dict(size=11, color=COLORS["text_primary"]),
            colorscale=[
                [0.0, COLORS["bg_surface"]],
                [0.5, "#1D4ED8"],
                [1.0, COLORS["accent"]],
            ],
            showscale=True,
            colorbar=dict(
                title=dict(text="Var Contrib (₹)", font=dict(size=11, color=COLORS["text_secondary"])),
                tickfont=dict(size=10, color=COLORS["text_secondary"]),
                thickness=12,
                outlinewidth=0,
            ),
            hovertemplate="<b>%{y} · %{x} IST</b><br>Var Contrib: ₹%{z:,.0f}<extra></extra>",
        )
    )
    fig.update_xaxes(title_text="Night Hour (IST)", showgrid=False)
    fig.update_yaxes(title_text="", showgrid=False)
    return prepare_figure(fig, height=300, show_legend=False)


def make_city_margin_bars(city_df: pd.DataFrame, selected_city: str | None = None) -> go.Figure:
    """Horizontal bars of Night Contribution Margin % by city with break-even zero line."""
    ensure_plotly_template()
    night = city_df[city_df["is_night"] == True].copy()  # noqa: E712
    night["margin_pct"] = (
        night["total_contribution"].astype(float)
        / night["net_revenue"].replace(0, float("nan")).astype(float)
    ) * 100.0
    night = night.sort_values("margin_pct", ascending=True)
    worst_city = str(night.iloc[0]["city"]) if not night.empty else ""
    focus_city = selected_city or worst_city
    colors = []
    for _, row in night.iterrows():
        c_name = str(row["city"])
        val = float(row["margin_pct"])
        if c_name == focus_city:
            colors.append(COLORS["neg"] if val < 0 else COLORS["pos"])
        else:
            colors.append(COLORS["bar_muted"])

    margins_pct = [float(m) for m in night["margin_pct"]]
    text_pos = ["inside" if abs(m) >= 18.0 else "outside" for m in margins_pct]
    fig = go.Figure(
        go.Bar(
            orientation="h",
            y=night["city"],
            x=night["margin_pct"],
            marker_color=colors,
            text=[
                f"{float(m):.1f}% ({inr(float(cpo), 2)})"
                for m, cpo in zip(night["margin_pct"], night["contribution_per_order"])
            ],
            textposition=text_pos,
            insidetextanchor="middle",
            constraintext="none",
            textfont=dict(size=11, color=COLORS["text_primary"]),
            hovertemplate=(
                "<b>%{y} (Night)</b><br>"
                "Net Margin: %{x:.1f}%<extra></extra>"
            ),
        )
    )
    min_x = float(night["margin_pct"].min()) if not night.empty else -50.0
    fig.add_vline(x=0, line_dash="dash", line_color=COLORS["border_strong"], line_width=1.5)
    fig.update_xaxes(title_text="Net Margin (% of Net Revenue)", range=[min(min_x * 1.15, -52), 8])
    fig.update_yaxes(showgrid=False)
    return prepare_figure(fig, height=290, show_legend=False)


def make_store_utilisation_quadrant_scatter(store_df: pd.DataFrame, selected_city: str | None = None) -> go.Figure:
    """Hero quadrant scatter of store orders/night vs net contrib/order with labelled Fix/Scale/Review/Exit zones."""
    ensure_plotly_template()
    df = store_df.copy()
    be_x = 47.2

    healthy = df[df["net_contrib_per_order"] >= 0]
    loss = df[df["net_contrib_per_order"] < 0]

    # Radial pixel callout offsets keep tight clusters (HYD/GUR, MUM, BLR) 100% legible without overlap
    label_offsets: dict[str, tuple[int, int]] = {
        "SHYD03": (-28, -34),
        "SGUR02": (42, -32),
        "SGUR03": (60, -14),
        "SGUR01": (64, 2),
        "SGUR00": (64, 16),
        "SHYD01": (-58, -16),
        "SHYD00": (-62, -2),
        "SHYD02": (-54, 14),
        "SMUM02": (36, -12),
        "SMUM01": (-44, -14),
        "SMUM03": (28, 20),
        "SMUM00": (-44, 14),
        "SBEN01": (40, -10),
        "SBEN00": (44, 14),
        "SBEN02": (6, 26),
        "SBEN03": (-40, -14),
    }

    fig = go.Figure()
    if not loss.empty:
        loss_colors = [
            COLORS["neg"] if (selected_city is None or str(c) == selected_city) else COLORS["bar_muted"]
            for c in loss["city"]
        ]
        fig.add_trace(
            go.Scatter(
                name="Loss-making (<₹0)",
                x=loss["avg_orders_per_night"],
                y=loss["net_contrib_per_order"],
                mode="markers",
                marker=dict(
                    size=12,
                    color=loss_colors,
                    line=dict(width=1, color=COLORS["border_subtle"]),
                ),
                customdata=[
                    [str(r["store_id"]), str(r["city"]), int(r["total_night_orders"]), inr(float(r["total_contribution"]), 0), f"{float(r['breakeven_orders_per_night']):.1f}"]
                    for _, r in loss.iterrows()
                ],
                hovertemplate=(
                    "<b>%{customdata[0]} (%{customdata[1]})</b><br>"
                    "Avg/Night: %{x:.2f} orders (BE: %{customdata[4]})<br>"
                    "Net/Order: ₹%{y:,.2f}<br>"
                    "Total Contrib: %{customdata[3]} (%{customdata[2]:,} orders)<extra></extra>"
                ),
            )
        )
    if not healthy.empty:
        fig.add_trace(
            go.Scatter(
                name="Profitable (≥₹0)",
                x=healthy["avg_orders_per_night"],
                y=healthy["net_contrib_per_order"],
                mode="markers",
                marker=dict(
                    size=14,
                    color=COLORS["pos"],
                    symbol="diamond",
                    line=dict(width=1, color=COLORS["bg_canvas"]),
                ),
                customdata=[
                    [str(r["store_id"]), str(r["city"]), int(r["total_night_orders"]), inr(float(r["total_contribution"]), 0), f"{float(r['breakeven_orders_per_night']):.1f}"]
                    for _, r in healthy.iterrows()
                ],
                hovertemplate=(
                    "<b>%{customdata[0]} (%{customdata[1]})</b><br>"
                    "Avg/Night: %{x:.2f} orders (BE: %{customdata[4]})<br>"
                    "Net/Order: ₹%{y:,.2f}<br>"
                    "Total Contrib: %{customdata[3]} (%{customdata[2]:,} orders)<extra></extra>"
                ),
            )
        )

    min_x = min(float(df["avg_orders_per_night"].min()) - 5, 16.5)
    max_x = max(float(df["avg_orders_per_night"].max()) + 7, 55.0)
    min_y = min(float(df["net_contrib_per_order"].min()) - 12, -66.0)
    max_y = max(float(df["net_contrib_per_order"].max()) + 16, 18.0)

    fig.add_hline(y=0, line_dash="dash", line_color=COLORS["border_strong"], line_width=1.2)
    fig.add_vline(x=be_x, line_dash="dot", line_color=COLORS["warn"], line_width=1.2)

    for _, r in df.iterrows():
        sid = str(r["store_id"])
        ax, ay = label_offsets.get(sid, (0, -18))
        is_pos = float(r["net_contrib_per_order"]) >= 0
        is_dim = selected_city is not None and str(r["city"]) != selected_city and not is_pos
        fig.add_annotation(
            x=float(r["avg_orders_per_night"]),
            y=float(r["net_contrib_per_order"]),
            text=sid,
            showarrow=True,
            arrowhead=0,
            arrowwidth=1,
            arrowcolor=COLORS["border_strong"],
            ax=ax,
            ay=ay,
            font=dict(
                size=10,
                color=COLORS["pos_soft"] if is_pos else (COLORS["text_muted"] if is_dim else COLORS["text_secondary"]),
            ),
        )

    quad_font = dict(size=11, color=COLORS["text_muted"])
    fig.add_annotation(x=max_x - 0.8, y=max_y - 0.8, text="SCALE (High Vol · Profitable)", showarrow=False, xanchor="right", yanchor="top", font=quad_font)
    fig.add_annotation(x=min_x + 0.8, y=max_y - 0.8, text="REVIEW (Low Vol · Profitable)", showarrow=False, xanchor="left", yanchor="top", font=quad_font)
    fig.add_annotation(x=max_x - 0.8, y=min_y + 0.8, text="FIX (High Vol · Loss)", showarrow=False, xanchor="right", yanchor="bottom", font=quad_font)
    fig.add_annotation(x=min_x + 0.8, y=min_y + 0.8, text="EXIT / CONSOLIDATE (Low Vol · Loss)", showarrow=False, xanchor="left", yanchor="bottom", font=dict(size=11, color=COLORS["neg_soft"]))

    fig.update_xaxes(title_text="Observed Avg Orders / Store-Night", range=[min_x, max_x])
    fig.update_yaxes(title_text="Net Contribution / Order (₹)", range=[min_y, max_y])
    return prepare_figure(fig, height=360, show_legend=True)


def make_scenario_bridge_chart(sim: Any) -> go.Figure:
    """Exact sequential waterfall bridge decomposing Observed Baseline -> lever effects -> Simulated Contribution."""
    ensure_plotly_template()
    b, s = sim.baseline, sim.simulated
    n0 = float(b.orders)
    n1 = float(s.orders)

    d_margin = n0 * (
        s.gross_margin_rate * max(s.aov - s.avg_discount, 0.0)
        - b.gross_margin_rate * max(b.aov - b.avg_discount, 0.0)
    )
    d_fee = n0 * (s.avg_delivery_fee - b.avg_delivery_fee)
    d_var_cost = -n0 * (s.variable_cost_per_order - b.variable_cost_per_order)
    d_volume = (n1 - n0) * s.variable_contribution_per_order
    d_fixed = -(s.total_fixed_store_cost - b.total_fixed_store_cost)

    labels = ["Observed Baseline", "AOV & Promo", "Delivery Fee", "Rider & Pkg", "Volume Scale", "Store Fixed Cost", "Modelled Sim"]
    measures = ["absolute", "relative", "relative", "relative", "relative", "relative", "total"]
    y_vals = [b.total_contribution, d_margin, d_fee, d_var_cost, d_volume, d_fixed, s.total_contribution]

    fig = go.Figure(
        go.Waterfall(
            orientation="v",
            measure=measures,
            x=labels,
            y=y_vals,
            text=[inr(float(v), compact=True, signed=(m == "relative")) for v, m in zip(y_vals, measures)],
            textposition="outside",
            textfont=dict(size=11, color=COLORS["text_secondary"]),
            increasing=dict(marker=dict(color=COLORS["pos"])),
            decreasing=dict(marker=dict(color=COLORS["neg"])),
            totals=dict(marker=dict(color=COLORS["pos"] if s.total_contribution >= 0 else COLORS["neg"])),
            connector=dict(line=dict(color=COLORS["border_strong"], width=1)),
        )
    )
    fig.update_yaxes(title_text="8-Week Night Contribution (₹)")
    return prepare_figure(fig, height=320, show_legend=False)


def make_recommendations_quadrant(items: list[dict[str, Any]]) -> go.Figure:
    """Compact 2x2 scatter comparing Effort vs Verified 8-Week INR Impact across recommendations."""
    ensure_plotly_template()
    p0 = [it for it in items if "P0" in str(it["priority"])]
    other = [it for it in items if "P0" not in str(it["priority"])]
    fig = go.Figure()
    for name, subset, clr in (
        ("P0 Immediate", p0, COLORS["accent"]),
        ("P1 / P2 High-Leverage", other, COLORS["neutral_data"]),
    ):
        if subset:
            positions = [
                "top left" if "Audit Night Refunds" in str(it["short_label"]) else "top center"
                for it in subset
            ]
            fig.add_trace(
                go.Scatter(
                    name=name,
                    x=[it["effort_score"] for it in subset],
                    y=[it["impact_8w_lakh"] for it in subset],
                    mode="markers+text",
                    text=[it["short_label"] for it in subset],
                    textposition=positions,
                    textfont=dict(size=11, color=COLORS["text_primary"]),
                    marker=dict(size=12, color=clr, line=dict(width=1, color=COLORS["bg_canvas"])),
                    hovertemplate="<b>%{text}</b><br>Effort: %{x:.1f}/5<br>8w Lever Scope: ₹%{y:.2f} L<extra></extra>",
                )
            )
    fig.update_xaxes(title_text="Operational Effort (1 = Pricing Toggle, 5 = Infra Shift)", range=[0.4, 5.1], dtick=1)
    fig.update_yaxes(title_text="8-Week Lever Scope (₹ Lakhs)", range=[-0.5, 6.8])
    return prepare_figure(fig, height=290, show_legend=True)


def make_experiment_order_ci_chart(tests: dict[str, Any]) -> go.Figure:
    """Horizontal point-estimate + Welch & Bootstrap 95% CI whisker plot for order-rate ITT effects."""
    ensure_plotly_template()
    rows = [
        {
            "label": "Night Orders / User<br>(p = 1.66e-10 · Sig.)",
            "est": float(tests["orders_per_user_diff"]),
            "w_lo": float(tests["orders_per_user_ci95"][0]),
            "w_hi": float(tests["orders_per_user_ci95"][1]),
            "b_lo": float(tests["orders_per_user_boot_ci95"][0]),
            "b_hi": float(tests["orders_per_user_boot_ci95"][1]),
            "color": COLORS["pos"],
            "verdict": "Significant lift",
        },
        {
            "label": "Day Orders / User<br>(p = 0.275 · Inconclusive)",
            "est": float(tests["day_orders_diff"]),
            "w_lo": float(tests["day_orders_ci95"][0]),
            "w_hi": float(tests["day_orders_ci95"][1]),
            "b_lo": float(tests["day_orders_boot_ci95"][0]),
            "b_hi": float(tests["day_orders_boot_ci95"][1]),
            "color": COLORS["warn"],
            "verdict": "No measurable shift (crosses 0)",
        },
    ]
    fig = go.Figure()
    for r in rows:
        # Outer Welch 95% CI whisker
        fig.add_trace(
            go.Scatter(
                x=[r["w_lo"], r["w_hi"]],
                y=[r["label"], r["label"]],
                mode="lines",
                line=dict(color=r["color"], width=4),
                showlegend=False,
                hoverinfo="skip",
            )
        )
        # Inner point estimate + Bootstrap marker metadata
        fig.add_trace(
            go.Scatter(
                x=[r["est"]],
                y=[r["label"]],
                mode="markers+text",
                text=[f"{r['est']:+.4f}"],
                textposition="top center",
                textfont=dict(size=11, color=COLORS["text_primary"]),
                marker=dict(size=11, color=r["color"], line=dict(width=1.5, color=COLORS["bg_canvas"])),
                name=r["verdict"],
                customdata=[[r["w_lo"], r["w_hi"], r["b_lo"], r["b_hi"]]],
                hovertemplate=(
                    "<b>%{y}</b><br>"
                    "Diff: %{x:+.4f} orders/user<br>"
                    "Welch 95% CI: [%{customdata[0]:+.4f}, %{customdata[1]:+.4f}]<br>"
                    "Boot 95% CI: [%{customdata[2]:+.4f}, %{customdata[3]:+.4f}]<extra></extra>"
                ),
            )
        )
    fig.add_vline(x=0, line_dash="dash", line_color=COLORS["border_strong"], line_width=1.5)
    fig.update_xaxes(title_text="ITT Effect (Orders / User)", range=[-0.045, 0.145])
    fig.update_yaxes(showgrid=False, categoryorder="array", categoryarray=[r["label"] for r in reversed(rows)], range=[-0.35, 1.65])
    return prepare_figure(fig, height=250, show_legend=False)


def make_experiment_var_ci_chart(tests: dict[str, Any]) -> go.Figure:
    """Horizontal point-estimate + Welch & Bootstrap 95% CI whisker plot for Var Contrib / User (₹)."""
    ensure_plotly_template()
    est = float(tests["var_contrib_per_user_diff"])
    w_lo, w_hi = float(tests["var_contrib_per_user_ci95"][0]), float(tests["var_contrib_per_user_ci95"][1])
    b_lo, b_hi = float(tests["var_contrib_per_user_boot_ci95"][0]), float(tests["var_contrib_per_user_boot_ci95"][1])
    conv_est = float(tests["conversion_diff_pp"])
    cw_lo, cw_hi = float(tests["conversion_ci95_pp"][0]), float(tests["conversion_ci95_pp"][1])
    # Display Var Contrib / Assigned User (INR) cleanly with 0 reference line
    lbl = "Var Contrib / User (₹)<br>(p = 5.50e-48 · Sig. Loss)"
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=[w_lo, w_hi],
            y=[lbl, lbl],
            mode="lines",
            line=dict(color=COLORS["neg"], width=4),
            showlegend=False,
            hoverinfo="skip",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=[b_lo, b_hi],
            y=[lbl, lbl],
            mode="markers",
            marker=dict(symbol="line-ns-open", size=12, color=COLORS["text_primary"]),
            name="Bootstrap 95% CI",
            hoverinfo="skip",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=[est],
            y=[lbl],
            mode="markers+text",
            text=[f"{inr(est, 2, signed=True)}"],
            textposition="top center",
            textfont=dict(size=11, color=COLORS["neg_soft"]),
            marker=dict(size=12, color=COLORS["neg"], line=dict(width=1.5, color=COLORS["bg_canvas"])),
            name="Welch Point Est.",
            customdata=[[w_lo, w_hi, b_lo, b_hi, conv_est, cw_lo, cw_hi]],
            hovertemplate=(
                "<b>Var Contrib / Assigned User</b><br>"
                "Diff: ₹%{x:+.2f}/user<br>"
                "Welch 95% CI: [₹%{customdata[0]:+.2f}, ₹%{customdata[1]:+.2f}]<br>"
                "Boot 95% CI: [₹%{customdata[2]:+.2f}, ₹%{customdata[3]:+.2f}]<extra></extra>"
            ),
        )
    )
    fig.add_vline(x=0, line_dash="dash", line_color=COLORS["border_strong"], line_width=1.5)
    fig.update_xaxes(title_text="ITT Effect (₹ / Assigned User)", range=[-16.5, 3.0])
    fig.update_yaxes(showgrid=False)
    return prepare_figure(fig, height=250, show_legend=False)


def make_city_experiment_bars(city_exp_df: pd.DataFrame) -> go.Figure:
    """Zero-based grouped bar chart comparing Control vs Free Delivery total variable contribution by city."""
    ensure_plotly_template()
    order = ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]
    df = city_exp_df.copy()
    fig = go.Figure()
    for arm, label, clr in (
        ("control", "Control (₹25 Fee)", COLORS["neutral_data"]),
        ("free_delivery", "Free Delivery (₹0 Fee)", COLORS["accent"]),
    ):
        sub = df[df["experiment_group"] == arm].set_index("city").reindex(order).reset_index()
        fig.add_trace(
            go.Bar(
                name=label,
                x=sub["city"],
                y=sub["total_var_contrib"],
                marker_color=clr,
                text=[inr(float(v), compact=True) for v in sub["total_var_contrib"]],
                textposition="outside",
                textfont=dict(size=11, color=COLORS["text_secondary"]),
                customdata=sub["avg_var_contrib"],
                hovertemplate=(
                    "<b>%{x} · " + label + "</b><br>"
                    "Total Var Contrib: %{text}<br>"
                    "Avg Var / Order: ₹%{customdata:,.2f}<extra></extra>"
                ),
            )
        )
    max_y = float(df["total_var_contrib"].max()) if not df.empty else 300000.0
    fig.update_layout(barmode="group")
    fig.update_yaxes(title_text="Variable Contribution (₹)", range=[0, max_y * 1.18])
    return prepare_figure(fig, height=300, show_legend=True)


def make_customer_overlap_stacked_bar(seg_df: pd.DataFrame) -> go.Figure:
    """100% horizontal stacked bar showing post-launch user overlap segments (no pie charts)."""
    ensure_plotly_template()
    palette_order = [
        ("Night + Day", COLORS["pos"]),
        ("Night Only", COLORS["accent"]),
        ("Day Only", COLORS["neutral_data"]),
        ("Inactive Since Launch", COLORS["border_strong"]),
    ]
    seg_map = seg_df.set_index("customer_segment")
    fig = go.Figure()
    for seg_name, clr in palette_order:
        if seg_name not in seg_map.index:
            continue
        row = seg_map.loc[seg_name]
        share = float(row["customer_share_pct"])
        cnt = int(row["customers"])
        fig.add_trace(
            go.Bar(
                name=f"{seg_name} ({share:.1f}%)",
                y=["Assigned Base (100%)"],
                x=[share],
                orientation="h",
                marker_color=clr,
                text=[f"{share:.1f}%"] if share >= 7.0 else [""],
                textposition="inside",
                insidetextanchor="middle",
                textfont=dict(size=11, color=COLORS["text_primary"]),
                customdata=[[cnt, int(row["total_night_orders"])]],
                hovertemplate=(
                    f"<b>{seg_name}</b><br>"
                    "Share: %{x:.2f}%<br>"
                    "Customers: %{customdata[0]:,}<br>"
                    "Night Orders: %{customdata[1]:,}<extra></extra>"
                ),
            )
        )
    fig.update_layout(barmode="stack")
    fig.update_xaxes(title_text="Share of Customers (%)", range=[0, 100], ticksuffix="%")
    fig.update_yaxes(showgrid=False)
    return prepare_figure(fig, height=230, show_legend=True)


def make_night_frequency_bar(freq_df: pd.DataFrame) -> go.Figure:
    """Zero-based bar chart of night order frequency per active customer (repeat vs 1-order)."""
    ensure_plotly_template()
    df = freq_df.sort_values("night_order_count").copy()
    colors = [COLORS["warn"] if int(k) == 1 else COLORS["accent"] for k in df["night_order_count"]]
    fig = go.Figure(
        go.Bar(
            x=df["night_order_count"],
            y=df["customer_count"],
            marker_color=colors,
            text=[f"{int(v):,}" for v in df["customer_count"]],
            textposition="outside",
            textfont=dict(size=10, color=COLORS["text_secondary"]),
            customdata=df["total_orders"],
            hovertemplate=(
                "<b>%{x} night orders (8w)</b><br>"
                "Customers: %{y:,}<br>"
                "Night Orders: %{customdata:,}<extra></extra>"
            ),
        )
    )
    max_y = float(df["customer_count"].max()) if not df.empty else 2100.0
    fig.update_xaxes(title_text="Night Orders Placed in 8-Week Window", dtick=1)
    fig.update_yaxes(title_text="Active Night Customers", range=[0, max_y * 1.16])
    return prepare_figure(fig, height=280, show_legend=False)

