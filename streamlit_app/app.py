"""NIGHT OWL — Night Operations Intelligence & Profitability Decision Engine."""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

# Ensure project root is importable regardless of launch working directory
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from streamlit_app.components.kpis import render_page_data_source_banner  # noqa: E402
from streamlit_app.services.data_service import resolve_warehouse_mode  # noqa: E402

st.set_page_config(
    page_title="NIGHT OWL | Ziptto Operations & Profitability Engine",
    page_icon="🦉",
    layout="wide",
    initial_sidebar_state="expanded",
)

css_path = Path(__file__).resolve().parent / "assets" / "style.css"
if css_path.exists():
    st.markdown(f"<style>{css_path.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)

if "night_owl_runtime_offline" in st.session_state:
    # Re-probe live availability cleanly on explicit page reload / rerun
    st.session_state.pop("night_owl_runtime_offline", None)

mode, mode_msg = resolve_warehouse_mode()

with st.sidebar:
    st.title("🦉 NIGHT OWL")
    st.caption("Ziptto Night Operations Intelligence & Profitability Decision Engine")
    if mode == "live":
        st.success(mode_msg)
    else:
        st.warning(mode_msg)
        st.caption(
            "Fallback uses verified aggregate views only (no raw orders, customer PII, or credentials)."
        )
    btn_label = "Retry Live Neon Connection" if mode == "offline" else "Refresh Cached Metrics"
    if st.button(btn_label, width="stretch"):
        st.cache_data.clear()
        st.session_state.pop("night_owl_runtime_offline", None)
        st.rerun()

render_page_data_source_banner(mode, mode_msg if mode == "offline" else "")

pages = {
    "Executive Intelligence": [
        st.Page("views/01_executive_overview.py", title="Executive Overview", icon="📊", default=True),
        st.Page("views/02_hourly_operations.py", title="Hourly Operations", icon="🕒"),
        st.Page("views/03_city_performance.py", title="City & Store Performance", icon="🏙️"),
        st.Page("views/04_customer_experiment.py", title="Customers & Experiment", icon="🧪"),
    ],
    "Decision Engine": [
        st.Page("views/05_scenario_simulator.py", title="Scenario Simulator", icon="🎛️"),
        st.Page("views/06_recommendations.py", title="Recommendations & Audit", icon="🧭"),
    ],
}

nav = st.navigation(pages)
nav.run()
