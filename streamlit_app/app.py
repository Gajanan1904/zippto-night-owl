"""NIGHT OWL — Night Operations Intelligence & Profitability Decision Engine."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

# Ensure project root always takes precedence on sys.path regardless of CWD or cloud launcher
PROJECT_ROOT = Path(__file__).resolve().parent.parent
_project_root_str = str(PROJECT_ROOT)
if not sys.path or sys.path[0] != _project_root_str:
    if _project_root_str in sys.path:
        sys.path.remove(_project_root_str)
    sys.path.insert(0, _project_root_str)

_LOCAL_PACKAGE_PREFIXES: tuple[str, ...] = ("config", "src", "streamlit_app")
_STAMP_ATTR = "_night_owl_module_stamps"


def _is_local_project_module(mod_name: str) -> bool:
    return any(
        mod_name == prefix or mod_name.startswith(f"{prefix}.")
        for prefix in _LOCAL_PACKAGE_PREFIXES
    )


def _file_stamp(file_path: Path) -> tuple[int, int] | None:
    try:
        st_stat = file_path.stat()
        return (st_stat.st_mtime_ns, st_stat.st_size)
    except OSError:
        return None


def _snapshot_stamp(project_root: Path) -> tuple[int, int] | None:
    return _file_stamp(project_root / "streamlit_app" / "data" / "offline_demo_snapshot.json")


def _sync_stale_project_modules(project_root: Path) -> bool:
    """Evict stale cached project modules in warm Cloud containers after git pulls.

    Streamlit Community Cloud re-executes app.py via git pull without restarting the
    Python worker when requirements.txt is unchanged, leaving earlier revisions of
    imported submodules in sys.modules.
    """
    stamps: dict[str, tuple[int, int]] | None = getattr(sys, _STAMP_ATTR, None)
    loaded_local = [
        (name, mod)
        for name, mod in list(sys.modules.items())
        if _is_local_project_module(name) and name != "__main__"
    ]

    needs_refresh = False
    if stamps is None:
        if loaded_local:
            needs_refresh = True
    elif _snapshot_stamp(project_root) != stamps.get("__snapshot_json__"):
        needs_refresh = True
    else:
        for name, mod in loaded_local:
            mod_file = getattr(mod, "__file__", None)
            if mod_file and _file_stamp(Path(mod_file)) != stamps.get(name):
                needs_refresh = True
                break

    if needs_refresh:
        for name, _ in loaded_local:
            sys.modules.pop(name, None)
        importlib.invalidate_caches()
        setattr(sys, _STAMP_ATTR, {})
        return True

    if stamps is None:
        setattr(sys, _STAMP_ATTR, {})
    return False


def _record_project_module_stamps(project_root: Path) -> None:
    """Record on-disk stamps of loaded project modules to detect future hot-updates."""
    recorded: dict[str, tuple[int, int]] = {}
    snap_stamp = _snapshot_stamp(project_root)
    if snap_stamp is not None:
        recorded["__snapshot_json__"] = snap_stamp
    for name, mod in list(sys.modules.items()):
        if not _is_local_project_module(name) or name == "__main__":
            continue
        mod_file = getattr(mod, "__file__", None)
        if mod_file:
            stamp = _file_stamp(Path(mod_file))
            if stamp is not None:
                recorded[name] = stamp
    setattr(sys, _STAMP_ATTR, recorded)


_stale_modules_refreshed = _sync_stale_project_modules(PROJECT_ROOT)

import streamlit as st  # noqa: E402

st.set_page_config(
    page_title="NIGHT OWL | Ziptto Operations & Profitability Engine",
    page_icon="🦉",
    layout="wide",
    initial_sidebar_state="expanded",
)

if _stale_modules_refreshed:
    st.cache_data.clear()
    st.cache_resource.clear()

from streamlit_app.components.kpis import render_page_data_source_banner  # noqa: E402
from streamlit_app.services.data_service import resolve_warehouse_mode  # noqa: E402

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
        st.Page("views/07_ai_analyst.py", title="AI Analyst", icon="🤖"),
    ],
}

try:
    nav = st.navigation(pages)
    nav.run()
finally:
    _record_project_module_stamps(PROJECT_ROOT)
