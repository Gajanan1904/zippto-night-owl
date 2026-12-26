"""Backward-compatible thin shim delegating formatting and banners to the unified `ui/` system."""

from __future__ import annotations

from ui.components import badge, state_offline
from ui.formatters import inr

_KIND_TO_TONE = {
    "observed": ("pos", "OBSERVED HISTORICAL"),
    "assumed": ("warn", "USER ASSUMPTION"),
    "modelled": ("accent", "MODELLED ESTIMATE"),
    "offline": ("warn", "OFFLINE AGGREGATE DEMO"),
}


def format_inr(value: float, decimals: int = 0, signed: bool = False) -> str:
    """Format monetary amounts in Indian rupee grouping via `ui.formatters.inr`."""
    return inr(value, decimals=decimals, signed=signed, compact=False)


def render_kpi_badge(kind: str, text: str) -> None:
    """Render semantic status pill via unified `ui.components.badge`."""
    tone, default_label = _KIND_TO_TONE.get(kind, ("pos", "OBSERVED HISTORICAL"))
    badge(text or default_label, tone=tone, chip=False)


def render_page_data_source_banner(mode: str, status_msg: str = "") -> None:
    """Display persistent offline snapshot notice via unified `ui.components.state_offline`."""
    if mode == "offline":
        state_offline(snapshot_msg=status_msg)
