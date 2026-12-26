"""Self-hosted Inter font-face loader and consolidated dark-mode CSS injection for Streamlit 1.69.0."""

from __future__ import annotations

import base64
from functools import lru_cache
from pathlib import Path

import streamlit as st

from ui.tokens import COLORS, RADII, SPACING

_FONTS_DIR = Path(__file__).resolve().parent / "assets" / "fonts"


@lru_cache(maxsize=1)
def _build_font_face_css() -> str:
    """Embed bundled Inter Latin WOFF2 files cleanly so offline mode needs zero external network requests."""
    specs = (
        ("Inter-Regular.woff2", 400),
        ("Inter-Medium.woff2", 500),
        ("Inter-SemiBold.woff2", 600),
    )
    rules: list[str] = []
    for filename, weight in specs:
        font_path = _FONTS_DIR / filename
        if not font_path.exists():
            continue
        encoded = base64.b64encode(font_path.read_bytes()).decode("ascii")
        rules.append(
            "@font-face {"
            "font-family: 'Inter';"
            f"font-weight: {weight};"
            "font-style: normal;"
            "font-display: swap;"
            f"src: url('data:font/woff2;base64,{encoded}') format('woff2');"
            "}"
        )
    return "\n".join(rules)


@lru_cache(maxsize=1)
def get_theme_css() -> str:
    """Build complete token-backed CSS stylesheet. Verified against streamlit==1.69.0."""
    fonts_css = _build_font_face_css()
    return f"""
<style>
{fonts_css}

:root {{
    --bg-canvas: {COLORS['bg_canvas']};
    --bg-sidebar: {COLORS['bg_sidebar']};
    --bg-surface: {COLORS['bg_surface']};
    --bg-surface-2: {COLORS['bg_surface_2']};
    --border-subtle: {COLORS['border_subtle']};
    --border-strong: {COLORS['border_strong']};
    --text-primary: {COLORS['text_primary']};
    --text-secondary: {COLORS['text_secondary']};
    --text-muted: {COLORS['text_muted']};
    --pos: {COLORS['pos']};
    --pos-soft: {COLORS['pos_soft']};
    --neg: {COLORS['neg']};
    --neg-soft: {COLORS['neg_soft']};
    --warn: {COLORS['warn']};
    --ai: {COLORS['ai']};
    --ai-soft: {COLORS['ai_soft']};
    --neutral-data: {COLORS['neutral_data']};
    --accent: {COLORS['accent']};
    --radius-card: {RADII['card']};
    --radius-control: {RADII['control']};
    --radius-chip: {RADII['chip']};
    --radius-pill: {RADII['pill']};
}}

/* Global Inter typography + numeric alignment (verified against streamlit==1.69.0) */
html, body, [class*="css"], .stApp {{
    font-family: 'Inter', -apple-system, 'Segoe UI', Roboto, sans-serif !important;
    background-color: var(--bg-canvas);
    color: var(--text-primary);
    line-height: 1.5;
}}

.block-container {{
    max-width: {SPACING['max_width']}px !important;
    padding: 48px {SPACING['page_pad']}px {SPACING['xl']}px !important;
}}

[data-testid="stSidebar"] {{
    background-color: var(--bg-sidebar) !important;
    border-right: 1px solid var(--border-subtle) !important;
}}

/* Numeric columns & KPI figures stay tabular for vertical scanability */
.no-kpi-value,
.no-mono,
[data-testid="stMetricValue"],
[data-testid="stDataFrame"] {{
    font-variant-numeric: tabular-nums !important;
    line-height: 1.35;
}}

/* Accessible focus rings and >=44px touch targets on interactive controls (streamlit==1.69.0) */
button,
[role="button"],
input,
select,
textarea,
[data-baseweb="select"] > div {{
    border-radius: var(--radius-control) !important;
    min-height: 44px;
}}

[data-testid="stButton"] button {{
    height: auto !important;
    min-height: 44px !important;
    padding: 6px 10px !important;
}}

[data-testid="stButton"] button p {{
    white-space: normal !important;
    overflow: visible !important;
    text-overflow: clip !important;
    line-height: 1.25 !important;
}}

button:focus-visible,
[role="button"]:focus-visible,
input:focus-visible,
select:focus-visible,
textarea:focus-visible,
a:focus-visible {{
    outline: 2px solid var(--border-strong) !important;
    outline-offset: 2px !important;
}}

/* Shared UI primitives */
.no-header {{
    display: flex;
    flex-wrap: wrap;
    align-items: flex-start;
    justify-content: space-between;
    gap: 12px;
    padding-bottom: 16px;
    margin-bottom: 16px;
    border-bottom: 1px solid var(--border-subtle);
}}

h1.no-header-title {{
    margin: 0 !important;
    padding: 0 !important;
    font-size: 24px !important;
    font-weight: 600 !important;
    line-height: 1.25 !important;
    letter-spacing: -0.01em !important;
    color: var(--text-primary) !important;
}}

.no-header-sub {{
    margin: 4px 0 0 0;
    font-size: 14px;
    font-weight: 400;
    color: var(--text-secondary);
}}

.no-header-pills {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
}}

.no-pill {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 4px 10px;
    border-radius: var(--radius-pill);
    font-size: 12px;
    font-weight: 500;
    line-height: 1.35;
    white-space: nowrap;
}}

.no-chip {{
    display: inline-flex;
    align-items: center;
    gap: 5px;
    padding: 3px 8px;
    border-radius: var(--radius-chip);
    background: var(--bg-surface-2);
    border: 1px solid var(--border-subtle);
    color: var(--text-secondary);
    font-size: 12px;
    font-weight: 500;
    font-variant-numeric: tabular-nums;
}}

.no-kpi-grid {{
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: {SPACING['lg']}px;
    margin-bottom: {SPACING['lg']}px;
}}

.no-kpi-grid-3 {{
    grid-template-columns: repeat(3, minmax(0, 1fr));
}}

.no-kpi-grid-2 {{
    grid-template-columns: repeat(2, minmax(0, 1fr));
}}

.no-kpi-card {{
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    border-radius: var(--radius-card);
    padding: {SPACING['card_pad']}px;
    display: flex;
    flex-direction: column;
    gap: 6px;
    min-width: 0;
}}

.no-kpi-top {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
}}

.no-kpi-label {{
    font-size: 12px;
    font-weight: 500;
    color: var(--text-muted);
    letter-spacing: 0.01em;
}}

.no-kpi-value {{
    font-size: clamp(20px, 1.55vw, 26px);
    font-weight: 600;
    line-height: 1.2;
    letter-spacing: -0.01em;
    color: var(--text-primary);
    overflow-wrap: break-word;
    word-break: normal;
}}

.no-kpi-delta {{
    font-size: 13px;
    font-weight: 500;
    line-height: 1.35;
    font-variant-numeric: tabular-nums;
}}

.no-kpi-meaning {{
    font-size: 12px;
    font-weight: 400;
    line-height: 1.4;
    color: var(--text-secondary);
    margin-top: 2px;
}}

.no-problem-banner {{
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    border-left: 3px solid var(--neg);
    border-radius: var(--radius-card);
    padding: 16px {SPACING['card_pad']}px;
    margin-bottom: {SPACING['xl']}px;
}}

.no-problem-eyebrow {{
    font-size: 12px;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    color: var(--neg-soft);
    margin-bottom: 4px;
}}

.no-problem-text {{
    font-size: 20px;
    font-weight: 500;
    line-height: 1.35;
    letter-spacing: -0.01em;
    color: var(--text-primary);
    margin: 0;
}}

.no-section-hdr {{
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    justify-content: space-between;
    gap: 8px;
    margin: 16px 0 8px 0;
}}

h2.no-section-title {{
    font-size: 14px !important;
    font-weight: 600 !important;
    text-transform: uppercase;
    letter-spacing: 0.04em !important;
    color: var(--text-secondary) !important;
    margin: 0 !important;
    padding: 0 !important;
    word-break: normal !important;
    overflow-wrap: normal !important;
}}

.no-chart-caption {{
    font-size: 12px;
    color: var(--text-secondary);
    margin: 4px 0 16px 2px;
    line-height: 1.45;
}}

.no-state-box {{
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    border-radius: var(--radius-card);
    padding: {SPACING['card_pad']}px;
    margin-bottom: {SPACING['lg']}px;
}}

.no-offline-strip {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
    background: rgba(245, 158, 11, 0.05);
    border: 1px solid rgba(245, 158, 11, 0.35);
    border-radius: var(--radius-card);
    padding: 10px 14px;
    margin-bottom: {SPACING['lg']}px;
    font-size: 13px;
    color: var(--text-primary);
}}

.no-chat-user-wrap {{
    display: flex;
    flex-direction: column;
    align-items: flex-end;
    margin: 4px 0 10px 0;
}}

.no-chat-role {{
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.04em;
    text-transform: uppercase;
    color: var(--text-muted);
    margin-bottom: 4px;
}}

.no-chat-user {{
    max-width: 84%;
    background: var(--bg-surface-2);
    border: 1px solid var(--border-strong);
    border-radius: var(--radius-card);
    padding: 10px 14px;
    font-size: 14px;
    color: var(--text-primary);
    line-height: 1.45;
}}

.no-chat-asst-hdr {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    padding-bottom: 8px;
    margin-bottom: 8px;
    border-bottom: 1px solid var(--border-subtle);
}}

.no-chat-asst-title {{
    display: inline-flex;
    align-items: center;
    gap: 7px;
    font-size: 12px;
    font-weight: 600;
    letter-spacing: 0.03em;
    text-transform: uppercase;
    color: var(--ai-soft);
}}

.no-chat-assistant-meta {{
    font-size: 12px;
    color: var(--text-muted);
    margin-top: 6px;
}}

.no-copilot-welcome {{
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    border-top: 2px solid var(--accent);
    border-radius: var(--radius-card);
    padding: 18px 20px;
    margin-bottom: 12px;
}}

.no-copilot-pillars {{
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 10px;
    margin-top: 14px;
}}

.no-copilot-pillar {{
    background: var(--bg-surface-2);
    border: 1px solid var(--border-subtle);
    border-radius: var(--radius-control);
    padding: 10px 12px;
}}

.no-rail-group-hdr {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    padding-bottom: 8px;
    margin-bottom: 10px;
    border-bottom: 1px solid var(--border-subtle);
}}

.no-kv-row {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    padding: 6px 0;
    border-bottom: 1px solid var(--border-subtle);
    font-size: 12px;
}}

.no-kv-row:last-child {{
    border-bottom: none;
    padding-bottom: 0;
}}

.no-composer-caption {{
    font-size: 12px;
    color: var(--text-muted);
    padding-top: 8px;
    margin-top: 6px;
    border-top: 1px solid var(--border-subtle);
}}

/* Integrated chat composer polish inside workspace column */
[data-testid="stChatInput"] {{
    background: var(--bg-surface) !important;
    border: 1px solid var(--border-strong) !important;
    border-radius: var(--radius-card) !important;
}}

@media (max-width: 768px) {{
    .no-copilot-pillars {{
        grid-template-columns: 1fr;
    }}
}}

.no-sidebar-brand {{
    padding: 2px 0 14px 0;
    margin-bottom: 12px;
    border-bottom: 1px solid var(--border-subtle);
}}

.no-sidebar-name {{
    font-size: 16px;
    font-weight: 600;
    letter-spacing: -0.01em;
    color: var(--text-primary);
    display: flex;
    align-items: center;
    gap: 8px;
}}

.no-sidebar-tag {{
    font-size: 12px;
    color: var(--text-secondary);
    margin-top: 4px;
    line-height: 1.4;
}}

/* Responsive rules across 1440 / 1024 / 768 / 390 px (streamlit==1.69.0) */
@media (max-width: 1024px) {{
    .no-kpi-grid,
    .no-kpi-grid-3 {{
        grid-template-columns: repeat(2, minmax(0, 1fr));
    }}
    [data-testid="stColumn"] [data-testid="stHorizontalBlock"] {{
        flex-wrap: wrap !important;
    }}
    [data-testid="stColumn"] [data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] {{
        flex: 1 1 140px !important;
        min-width: min(140px, 100%) !important;
    }}
    [data-baseweb="button-group"],
    [data-testid="stButtonGroup"],
    [data-testid="stButtonGroup"] > div,
    [data-testid="stPills"] [role="radiogroup"],
    div[role="radiogroup"] {{
        flex-wrap: wrap !important;
        overflow-x: visible !important;
        gap: 6px !important;
    }}
}}

@media (max-width: 640px) {{
    .block-container {{
        padding: 64px 12px 24px !important;
    }}
    .no-kpi-grid,
    .no-kpi-grid-3,
    .no-kpi-grid-2 {{
        grid-template-columns: 1fr;
    }}
    .no-kpi-value {{
        font-size: 24px;
    }}
    .no-problem-text {{
        font-size: 16px;
    }}
    div[data-testid="stHorizontalBlock"] {{
        flex-wrap: wrap !important;
        gap: 10px !important;
    }}
    div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] {{
        flex: 1 1 100% !important;
        min-width: 100% !important;
    }}
}}
</style>
"""


def inject_theme() -> None:
    """Inject design tokens, Inter self-hosted font faces, and base layout rules cleanly."""
    st.markdown(get_theme_css(), unsafe_allow_html=True)
