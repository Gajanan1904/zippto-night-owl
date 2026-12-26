"""Shared Streamlit application shell, sidebar brand chrome, status pill, and offline banner."""

from __future__ import annotations

import streamlit as st

from streamlit_app.services.data_service import resolve_warehouse_mode
from ui.charts import ensure_plotly_template
from ui.components import badge, sidebar_brand, state_offline
from ui.icons import brand_favicon_data_uri
from ui.theme import inject_theme


def configure_shell() -> None:
    """Apply consistent page config, SVG favicon, Inter dark theme CSS, and Plotly template once."""
    st.set_page_config(
        page_title="NIGHT OWL | Night Operations Intelligence",
        page_icon=brand_favicon_data_uri(),
        layout="wide",
        initial_sidebar_state="expanded",
    )
    inject_theme()
    ensure_plotly_template()


def render_shell_chrome() -> tuple[str, str]:
    """Render sidebar branding, warehouse health pill, refresh control, and non-blocking offline strip."""
    if "night_owl_runtime_offline" in st.session_state:
        st.session_state.pop("night_owl_runtime_offline", None)

    mode, mode_msg = resolve_warehouse_mode()

    with st.sidebar:
        sidebar_brand()
        if mode == "live":
            badge("Live · Neon Warehouse", tone="pos", icon_name="database")
        else:
            badge("Offline Snapshot", tone="warn", icon_name="wifi_off")
            st.caption(
                "Pre-computed aggregate views active. Zero raw orders, PII, or credentials."
            )

        btn_label = "Retry live connection" if mode == "offline" else "Refresh cached metrics"
        if st.button(btn_label, key="shell_refresh_btn", width="stretch"):
            st.cache_data.clear()
            st.session_state.pop("night_owl_runtime_offline", None)
            st.rerun()

    if mode == "offline":
        state_offline(mode_msg)

    return mode, mode_msg
