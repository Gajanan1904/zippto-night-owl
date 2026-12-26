"""Reusable enterprise UI components shared across every NIGHT OWL page."""

from __future__ import annotations

import html
from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from ui.charts import PLOTLY_CONFIG, prepare_figure
from ui.icons import svg_icon
from ui.tokens import COLORS, RADII, SEMANTIC_TONES


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _render_html(raw_html: str) -> None:
    """Flatten multi-line HTML so Streamlit's Markdown parser never treats 4-space lines as `<pre>` code."""
    flat = " ".join(line.strip() for line in raw_html.splitlines() if line.strip())
    st.markdown(flat, unsafe_allow_html=True)


def badge_html(text: str, tone: str = "neutral", icon_name: str | None = None, chip: bool = False) -> str:
    """Return safe HTML string for a status pill (`999px`) or evidence chip (`4px`)."""
    spec = SEMANTIC_TONES.get(tone, SEMANTIC_TONES["neutral"])
    ic = icon_name or spec["icon"]
    cls = "no-chip" if chip else "no-pill"
    icon_svg = svg_icon(ic, size=14, color=spec["text"]) if ic else ""
    style = (
        f"background:{spec['tint']};border:1px solid {spec['border']};color:{spec['text']};"
        if not chip
        else ""
    )
    return f'<span class="{cls}" style="{style}">{icon_svg}<span>{_esc(text)}</span></span>'


def badge(text: str, tone: str = "neutral", icon_name: str | None = None, chip: bool = False) -> None:
    """Render an accessible status pill or evidence chip paired with an icon."""
    _render_html(badge_html(text, tone=tone, icon_name=icon_name, chip=chip))


def page_header(
    title: str,
    subtitle: str,
    status_label: str = "",
    status_tone: str = "neutral",
    status_icon: str | None = None,
    secondary_label: str = "",
    secondary_tone: str = "neutral",
    secondary_icon: str | None = None,
) -> None:
    """Render uniform 24px/600 page header with subtitle and right-aligned status pills."""
    pills: list[str] = []
    if status_label:
        pills.append(badge_html(status_label, tone=status_tone, icon_name=status_icon))
    if secondary_label:
        pills.append(badge_html(secondary_label, tone=secondary_tone, icon_name=secondary_icon))
    pills_block = f'<div class="no-header-pills">{"".join(pills)}</div>' if pills else ""
    _render_html(
        f"""
        <div class="no-header">
            <div>
                <h1 class="no-header-title">{_esc(title)}</h1>
                <p class="no-header-sub">{_esc(subtitle)}</p>
            </div>
            {pills_block}
        </div>
        """
    )


def kpi_card(
    label: str,
    value: str,
    delta_text: str = "",
    tone: str = "neutral",
    meaning: str = "",
    icon_name: str | None = None,
    help_text: str = "",
) -> dict[str, str]:
    """Construct a structured KPI card specification rendered via `kpi_row()`."""
    return {
        "label": label,
        "value": value,
        "delta_text": delta_text,
        "tone": tone,
        "meaning": meaning,
        "icon_name": icon_name or SEMANTIC_TONES.get(tone, SEMANTIC_TONES["neutral"])["icon"],
        "help_text": help_text,
    }


def kpi_row(cards: list[dict[str, str]], columns: int | None = None) -> None:
    """Render 2–4 structured KPI cards in a responsive CSS grid (`4 -> 2 -> 1` breakpoints)."""
    if not cards:
        return
    n_cols = columns or min(4, len(cards))
    grid_mod = "no-kpi-grid-3" if n_cols == 3 else ("no-kpi-grid-2" if n_cols == 2 else "")
    html_cards: list[str] = []
    for c in cards:
        spec = SEMANTIC_TONES.get(c.get("tone", "neutral"), SEMANTIC_TONES["neutral"])
        icon_html = svg_icon(c.get("icon_name") or spec["icon"], size=20, color=spec["text"])
        delta_block = (
            f'<div class="no-kpi-delta" style="color:{spec["text"]};">{_esc(c["delta_text"])}</div>'
            if c.get("delta_text")
            else ""
        )
        meaning_block = (
            f'<div class="no-kpi-meaning">{_esc(c["meaning"])}</div>'
            if c.get("meaning")
            else ""
        )
        title_attr = f' title="{_esc(c["help_text"])}"' if c.get("help_text") else ""
        html_cards.append(
            " ".join(
                [
                    f'<div class="no-kpi-card"{title_attr}>',
                    f'<div class="no-kpi-top"><span class="no-kpi-label">{_esc(c["label"])}</span>{icon_html}</div>',
                    f'<div class="no-kpi-value">{_esc(c["value"])}</div>',
                    delta_block,
                    meaning_block,
                    "</div>",
                ]
            )
        )
    _render_html(f'<div class="no-kpi-grid {grid_mod}">{"".join(html_cards)}</div>')


def problem_callout(eyebrow: str, sentence: str) -> None:
    """Render the single high-signal auto-composed problem statement below Row 1."""
    _render_html(
        f"""
        <div class="no-problem-banner">
            <div class="no-problem-eyebrow">{_esc(eyebrow)}</div>
            <p class="no-problem-text">{_esc(sentence)}</p>
        </div>
        """
    )


def section(title: str, caption: str = "") -> None:
    """Render tracked 14px/600 uppercase section heading without raw `st.markdown('### ...')`."""
    cap = f'<span style="font-size:12px;color:{COLORS["text_muted"]};">{_esc(caption)}</span>' if caption else ""
    _render_html(f'<div class="no-section-hdr"><h2 class="no-section-title">{_esc(title)}</h2>{cap}</div>')


def chart(fig: go.Figure, takeaway: str = "", height: int = 300, show_legend: bool | None = None) -> None:
    """Apply canonical Plotly template, disable modebar, and render takeaway caption."""
    styled = prepare_figure(fig, height=height, show_legend=show_legend)
    st.plotly_chart(styled, width="stretch", config=PLOTLY_CONFIG)
    if takeaway:
        _render_html(f'<p class="no-chart-caption">{_esc(takeaway)}</p>')


def data_table(
    df: pd.DataFrame,
    column_config: dict[str, Any] | None = None,
    height: int | None = None,
) -> None:
    """Render standardized index-hidden Streamlit dataframe with horizontal mobile scrolling."""
    kwargs: dict[str, Any] = {
        "width": "stretch",
        "hide_index": True,
    }
    if column_config is not None:
        kwargs["column_config"] = column_config
    if height is not None:
        kwargs["height"] = height
    st.dataframe(df, **kwargs)


def state_offline(snapshot_msg: str = "") -> None:
    """Render persistent, non-blocking offline snapshot notice without faking live connectivity."""
    ic = svg_icon("wifi_off", size=16, color=COLORS["warn"])
    detail = f" — {_esc(snapshot_msg)}" if snapshot_msg else ""
    _render_html(
        f"""
        <div class="no-offline-strip">
            {ic}
            <span><strong>Offline snapshot mode</strong> · Verified pre-computed aggregates only (live DB paused{detail}). AI chat / live SQL features depend on connectivity and configured keys.</span>
        </div>
        """
    )


def state_empty(title: str, body: str, action_label: str = "", key: str = "empty_reset") -> bool:
    """Render empty-state box with optional reset button returning True when clicked."""
    ic = svg_icon("info", size=16, color=COLORS["text_secondary"])
    _render_html(
        f"""
        <div class="no-state-box">
            <div style="display:flex;align-items:center;gap:8px;font-weight:600;color:{COLORS['text_primary']};">
                {ic}<span>{_esc(title)}</span>
            </div>
            <p style="margin:6px 0 0 0;font-size:13px;color:{COLORS['text_secondary']};">{_esc(body)}</p>
        </div>
        """
    )
    if action_label:
        return st.button(action_label, key=key)
    return False


def state_error(title: str, body: str, error_code: str = "", retry_key: str = "") -> bool:
    """Render explicit non-traceback error card naming cause, code, and optional Retry action."""
    ic = svg_icon("alert_triangle", size=16, color=COLORS["neg_soft"])
    code_badge = f" · <code>{_esc(error_code)}</code>" if error_code else ""
    _render_html(
        f"""
        <div class="no-state-box" style="border-color:rgba(239,68,68,0.38);background:rgba(239,68,68,0.05);">
            <div style="display:flex;align-items:center;gap:8px;font-weight:600;color:{COLORS['neg_soft']};">
                {ic}<span>{_esc(title)}</span>{code_badge}
            </div>
            <p style="margin:6px 0 0 0;font-size:13px;color:{COLORS['text_primary']};">{_esc(body)}</p>
        </div>
        """
    )
    if retry_key:
        return st.button("Retry request", key=retry_key)
    return False


def state_loading(text: str) -> Any:
    """Return an inline Streamlit spinner naming the active warehouse/tool operation."""
    return st.spinner(text)


def sidebar_brand(title: str = "NIGHT OWL", tagline: str = "Ziptto Night Operations Intelligence & Profitability Engine") -> None:
    """Render sidebar brand block with single-family SVG mark and zero emojis."""
    brand_icon = svg_icon("bar_chart", size=18, color=COLORS["accent"])
    _render_html(
        f"""
        <div class="no-sidebar-brand">
            <div class="no-sidebar-name">{brand_icon}<span>{_esc(title)}</span></div>
            <div class="no-sidebar-tag">{_esc(tagline)}</div>
        </div>
        """
    )


def chat_user_bubble(prompt_text: str) -> None:
    """Render quiet right-aligned user prompt bubble with explicit role tag in AI Analyst."""
    _render_html(
        f"""
        <div class="no-chat-user-wrap">
            <span class="no-chat-role">You</span>
            <div class="no-chat-user">{_esc(prompt_text)}</div>
        </div>
        """
    )


def chat_assistant_header(
    provider_used: str,
    model_used: str,
    tool_count: int,
    unverified: bool = False,
) -> None:
    """Render compact assistant turn header distinguishing AI narrative cleanly."""
    ic = svg_icon("alert_triangle" if unverified else "terminal", size=14, color=COLORS["warn"] if unverified else COLORS["ai_soft"])
    meta_txt = (
        "Unverified response · no tool data"
        if unverified
        else f"{provider_used} ({model_used}) · {tool_count} tool{'s' if tool_count != 1 else ''} executed"
    )
    _render_html(
        f"""
        <div class="no-chat-asst-hdr">
            <span class="no-chat-asst-title">{ic}<span>NIGHT OWL Copilot</span></span>
            <span class="no-chip">{_esc(meta_txt)}</span>
        </div>
        """
    )


def copilot_welcome_card(wh_mode: str, ai_available: bool, provider: str, model: str) -> None:
    """Render balanced, factual empty-state copilot overview inside the conversation pane."""
    wh_label = "Offline aggregate snapshot" if wh_mode == "offline" else "Live Neon PostgreSQL warehouse"
    ai_label = f"{provider.title()} ({model}) ready" if ai_available else "Deterministic Tool Inspector active"
    pillars = [
        ("9 Allowlisted Tools", "Executive KPIs, hourly margin, city/store rank, experiment ITT, and scenarios."),
        ("Zero PII or Raw SQL", "Customer IDs/emails and unallowlisted SQL queries are blocked pre-flight."),
        ("Traceable Evidence", f"Currently reading from {wh_label}; {ai_label}."),
    ]
    pillar_html = "".join(
        f'<div class="no-copilot-pillar"><div style="font-size:12px;font-weight:600;color:{COLORS["text_primary"]};margin-bottom:3px;">{_esc(t)}</div>'
        f'<div style="font-size:12px;color:{COLORS["text_secondary"]};line-height:1.4;">{_esc(b)}</div></div>'
        for t, b in pillars
    )
    ic = svg_icon("terminal", size=16, color=COLORS["accent"])
    scope_tags = [
        "Executive Unit Economics",
        "Hourly & Night Window",
        "City & Store Rank",
        "Experiment ITT & CIs",
        "What-If Scenarios",
    ]
    scope_html = "".join(f'<span class="no-chip">{_esc(lbl)}</span>' for lbl in scope_tags)
    _render_html(
        f"""
        <div class="no-copilot-welcome">
            <div style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px;margin-bottom:6px;">
                <div style="display:flex;align-items:center;gap:8px;font-size:15px;font-weight:600;color:{COLORS['text_primary']};">
                    {ic}<span>Ask Ziptto Night Operations Copilot</span>
                </div>
                {badge_html("Read-Only Grounded Q&A", tone="accent", icon_name="shield", chip=True)}
            </div>
            <p style="margin:0;font-size:13px;color:{COLORS['text_secondary']};line-height:1.5;">
                Every quantitative claim is sourced from deterministic NIGHT OWL tools with explicit metric scope and statistical caveats. Choose a grouped prompt in the right rail or ask your own question below.
            </p>
            <div class="no-copilot-pillars">{pillar_html}</div>
            <div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:12px;padding-top:10px;border-top:1px solid {COLORS['border_subtle']};">
                {scope_html}
            </div>
        </div>
        """
    )


def rail_context_card(
    provider: str,
    model: str,
    available: bool,
    enabled: bool,
    wh_mode: str,
    tool_count: int,
    outage_code: str = "",
) -> None:
    """Render clean aligned key-value provider and warehouse context inside the right rail."""
    status_tone = "pos" if (available and not outage_code) else "warn"
    status_txt = (
        f"Runtime issue ({outage_code})"
        if outage_code
        else ("Ready" if available else ("Disabled" if not enabled else "Unavailable (Deterministic only)"))
    )
    wh_txt = "Offline snapshot" if wh_mode == "offline" else "Live Neon PostgreSQL"
    _render_html(
        f"""
        <div>
            <div class="no-kv-row"><span style="color:{COLORS['text_muted']};">Provider</span><span class="no-chip">{_esc(provider)} · {_esc(model)}</span></div>
            <div class="no-kv-row"><span style="color:{COLORS['text_muted']};">AI Status</span>{badge_html(status_txt, tone=status_tone, icon_name="check_circle" if status_tone == "pos" else "alert_triangle")}</div>
            <div class="no-kv-row"><span style="color:{COLORS['text_muted']};">Warehouse</span><span style="color:{COLORS['text_primary']};font-weight:500;">{_esc(wh_txt)}</span></div>
            <div class="no-kv-row"><span style="color:{COLORS['text_muted']};">Tools &amp; Memory</span><span style="color:{COLORS['text_secondary']};">{tool_count} allowlisted · Last 2 turns</span></div>
        </div>
        """
    )


def rail_group_header(title: str, tag: str, tone: str = "neutral", icon_name: str = "info") -> None:
    """Render compact category header with count pill inside right-rail prompt groups."""
    spec = SEMANTIC_TONES.get(tone, SEMANTIC_TONES["neutral"])
    ic = svg_icon(icon_name, size=14, color=spec["text"])
    _render_html(
        f"""
        <div class="no-rail-group-hdr">
            <span style="display:inline-flex;align-items:center;gap:6px;font-size:12px;font-weight:600;text-transform:uppercase;letter-spacing:0.04em;color:{COLORS['text_primary']};">
                {ic}<span>{_esc(title)}</span>
            </span>
            {badge_html(tag, tone=tone, icon_name=icon_name, chip=True)}
        </div>
        """
    )


def evidence_chips_row(chips: list[dict[str, str]]) -> None:
    """Render inline monospace evidence chips linking assistant claims to executed tools."""
    if not chips:
        return
    html_items = [
        badge_html(c["label"], tone=c.get("tone", "neutral"), icon_name=c.get("icon"), chip=True)
        for c in chips
    ]
    _render_html(f'<div style="display:flex;flex-wrap:wrap;gap:6px;margin:8px 0 6px 0;">{"".join(html_items)}</div>')


def recommendation_card(
    priority: str,
    title: str,
    target_scope: str,
    impact_basis: str,
    tone: str = "accent",
) -> None:
    """Render compact CFO action summary card inside Executive Overview right rail."""
    pill = badge_html(priority, tone=tone, icon_name="trending_up")
    _render_html(
        f"""
        <div class="no-state-box" style="padding:14px 16px;margin-bottom:10px;">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:6px;">
                {pill}
                <span style="font-size:12px;color:{COLORS['text_muted']};">{_esc(target_scope)}</span>
            </div>
            <div style="font-size:14px;font-weight:600;color:{COLORS['text_primary']};line-height:1.35;margin-bottom:4px;">{_esc(title)}</div>
            <div style="font-size:12px;color:{COLORS['text_secondary']};line-height:1.45;">{_esc(impact_basis)}</div>
        </div>
        """
    )


def assumptions_callout(title: str, bullets: list[str], tag: str = "Modelled, not a forecast") -> None:
    """Render always-visible modelling assumptions and limits card cleanly without expanders."""
    pill = badge_html(tag, tone="warn", icon_name="alert_triangle")
    li_html = "".join(f"<li style='margin:3px 0;'>{_esc(b)}</li>" for b in bullets)
    _render_html(
        f"""
        <div class="no-state-box" style="border-left:3px solid {COLORS['warn']};padding:14px 18px;">
            <div style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px;margin-bottom:6px;">
                <span style="font-size:13px;font-weight:600;color:{COLORS['text_primary']};">{_esc(title)}</span>
                {pill}
            </div>
            <ul style="margin:0;padding-left:18px;font-size:12px;color:{COLORS['text_secondary']};line-height:1.5;">
                {li_html}
            </ul>
        </div>
        """
    )


def rec_decision_header(
    priority: str,
    title: str,
    target_scope: str,
    impact_label: str,
    annualized_label: str,
    effort: str,
    confidence: str,
    owner: str,
    status: str = "Pending",
) -> None:
    """Render executive recommendation metadata card header paired with semantic pills."""
    p_tone = "neg" if "P0" in priority else "warn"
    st_tone = "pos" if status == "Accepted" else ("neg" if status == "Rejected" else "neutral")
    pills = (
        badge_html(priority, tone=p_tone, icon_name="trending_up")
        + " "
        + badge_html(f"Effort: {effort}", tone="neutral", chip=True)
        + " "
        + badge_html(f"Confidence: {confidence}", tone="accent", chip=True)
        + " "
        + badge_html(f"Owner: {owner}", tone="neutral", chip=True)
        + " "
        + badge_html(status, tone=st_tone)
    )
    _render_html(
        f"""
        <div style="margin-bottom:6px;">
            <div style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px;margin-bottom:8px;">
                <div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center;">{pills}</div>
                <span style="font-size:12px;color:{COLORS['text_muted']};">{_esc(target_scope)}</span>
            </div>
            <div style="display:flex;flex-wrap:wrap;align-items:baseline;justify-content:space-between;gap:12px;">
                <span style="font-size:16px;font-weight:600;color:{COLORS['text_primary']};">{_esc(title)}</span>
                <span class="no-kpi-delta" style="color:{COLORS['pos_soft']};">{_esc(impact_label)} · {_esc(annualized_label)}</span>
            </div>
        </div>
        """
    )


def experiment_arm_card(
    arm_name: str,
    badge_label: str,
    badge_tone: str,
    n_assigned: str,
    orders_per_user: str,
    conv_pct: str,
    repeat_pct: str,
    var_cpo: str,
    var_per_user: str,
    net_alloc_contrib: str,
    highlight: bool = False,
) -> None:
    """Render an aligned Control vs Variant summary card preserving ITT denominators."""
    border_col = COLORS["accent"] if highlight else COLORS["border_subtle"]
    val_col = COLORS["neg_soft"] if net_alloc_contrib.startswith("-") else COLORS["pos_soft"]
    _render_html(
        f"""
        <div style="background:{COLORS['bg_surface']};border:1px solid {border_col};border-radius:{RADII['card']};padding:14px 16px;margin-bottom:12px;">
            <div style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px;margin-bottom:10px;">
                <span style="font-size:15px;font-weight:600;color:{COLORS['text_primary']};">{_esc(arm_name)}</span>
                {badge_html(badge_label, tone=badge_tone, chip=True)}
            </div>
            <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:10px;font-variant-numeric:tabular-nums;">
                <div><div style="font-size:11px;color:{COLORS['text_muted']};">Assigned Users (ITT)</div><div style="font-size:15px;font-weight:600;color:{COLORS['text_primary']};">{_esc(n_assigned)}</div></div>
                <div><div style="font-size:11px;color:{COLORS['text_muted']};">Night Orders / User</div><div style="font-size:15px;font-weight:600;color:{COLORS['text_primary']};">{_esc(orders_per_user)}</div></div>
                <div><div style="font-size:11px;color:{COLORS['text_muted']};">Var Contrib / Order</div><div style="font-size:15px;font-weight:600;color:{COLORS['text_primary']};">{_esc(var_cpo)}</div></div>
                <div><div style="font-size:11px;color:{COLORS['text_muted']};">Conversion / Repeat</div><div style="font-size:13px;font-weight:500;color:{COLORS['text_secondary']};">{_esc(conv_pct)} / {_esc(repeat_pct)}</div></div>
                <div><div style="font-size:11px;color:{COLORS['text_muted']};">Var Contrib / User</div><div style="font-size:13px;font-weight:500;color:{COLORS['text_secondary']};">{_esc(var_per_user)}</div></div>
                <div><div style="font-size:11px;color:{COLORS['text_muted']};">Net Alloc Contrib</div><div style="font-size:13px;font-weight:600;color:{val_col};">{_esc(net_alloc_contrib)}</div></div>
            </div>
        </div>
        """
    )

