"""NIGHT OWL — Night Operations Intelligence & Profitability Decision Engine."""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

# Ensure project root is importable regardless of launch working directory
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from streamlit_app.services.data_service import check_db_health  # noqa: E402

st.set_page_config(
    page_title="NIGHT OWL | Ziptto Operations & Profitability Engine",
    page_icon="🦉",
    layout="wide",
    initial_sidebar_state="expanded",
)

css_path = Path(__file__).resolve().parent / "assets" / "style.css"
if css_path.exists():
    st.markdown(f"<style>{css_path.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)

with st.sidebar:
    st.title("🦉 NIGHT OWL")
    st.caption("Ziptto Night Operations Intelligence & Profitability Decision Engine")
    db_ok, db_msg = check_db_health()
    if db_ok:
        st.success(db_msg)
    else:
        st.error(db_msg)
        st.info(
            "Verify PostgreSQL is running, configure `.env`, and execute `python run_pipeline.py`."
        )
    if st.button("Refresh Cached Metrics", width="stretch"):
        st.cache_data.clear()
        st.rerun()

if not db_ok:
    st.error("PostgreSQL warehouse connection is required to display live analytical views.")
    st.stop()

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
