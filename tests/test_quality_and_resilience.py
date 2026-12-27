"""Tests covering Phase 1 statistical integrity, Phase 3 offline fallback, and outage resilience."""

from __future__ import annotations

import json
import logging
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scipy import stats

from config.settings import DatabaseConfig
from src.analytics.experiment_analysis import compute_experiment_statistics_from_df
from src.database.connection import test_connection as check_db_connection
from streamlit_app.services import data_service, offline_fallback


def _synthetic_itt_frame(n_free: int = 120, n_ctrl: int = 120) -> pd.DataFrame:
    """Create a synthetic assigned-user ITT dataset including 0-night-order customers."""
    rng = np.random.default_rng(123)
    free_night = np.concatenate([np.zeros(80), rng.integers(1, 5, size=n_free - 80)])
    ctrl_night = np.concatenate([np.zeros(85), rng.integers(1, 4, size=n_ctrl - 85)])
    free_var = free_night * 35.0
    ctrl_var = ctrl_night * 60.0
    free_day = rng.poisson(3.45, size=n_free).astype(float)
    ctrl_day = rng.poisson(3.42, size=n_ctrl).astype(float)
    return pd.DataFrame(
        {
            "customer_id": [f"SYN_F_{i}" for i in range(n_free)] + [f"SYN_C_{i}" for i in range(n_ctrl)],
            "experiment_group": ["free_delivery"] * n_free + ["control"] * n_ctrl,
            "night_orders_since_launch": np.concatenate([free_night, ctrl_night]),
            "night_variable_contribution": np.concatenate([free_var, ctrl_var]),
            "day_orders_since_launch": np.concatenate([free_day, ctrl_day]),
            "is_night_active": np.concatenate([(free_night > 0).astype(int), (ctrl_night > 0).astype(int)]),
        }
    )


def test_itt_statistics_welch_bootstrap_and_mde_consistency() -> None:
    """Verify ITT denominators retain zero-order users, match scipy Welch test, and produce deterministic bootstrap CIs."""
    df = _synthetic_itt_frame()
    res1 = compute_experiment_statistics_from_df(df, n_boot=300, seed=42)
    res2 = compute_experiment_statistics_from_df(df, n_boot=300, seed=42)

    assert res1["n_free"] == 120
    assert res1["n_control"] == 120
    assert res1["orders_per_user_boot_ci95"] == res2["orders_per_user_boot_ci95"]
    assert res1["day_orders_boot_ci95"] == res2["day_orders_boot_ci95"]

    free_vals = df.loc[df["experiment_group"] == "free_delivery", "night_orders_since_launch"].to_numpy()
    ctrl_vals = df.loc[df["experiment_group"] == "control", "night_orders_since_launch"].to_numpy()
    scipy_res = stats.ttest_ind(free_vals, ctrl_vals, equal_var=False)
    assert res1["orders_per_user_t"] == pytest.approx(float(scipy_res.statistic), abs=1e-4)
    assert res1["orders_per_user_p"] == pytest.approx(float(scipy_res.pvalue), abs=1e-4)
    assert res1["orders_per_user_ci95"][0] < res1["orders_per_user_diff"] < res1["orders_per_user_ci95"][1]
    assert res1["orders_per_user_mde_80"] > 0


def test_day_cannibalization_non_significance_does_not_claim_equivalence_when_ci_crosses_margin() -> None:
    """Verify exploratory TOST refuses equivalence when CI straddles narrow margin."""
    df = _synthetic_itt_frame(n_free=100, n_ctrl=100)
    res = compute_experiment_statistics_from_df(df, n_boot=200, seed=42)
    sens = res["cannibalization_sensitivity"]
    assert len(sens) == 3
    tight = next(item for item in sens if item["margin_orders_per_user"] == pytest.approx(0.05))
    # With n=100 per arm, Poisson(3.4) SE (~0.26) cannot clear ±0.05 equivalence margin
    assert tight["tost_p_value"] > 0.05
    assert tight["detection_power_pct"] < 50.0


def test_experiment_raises_on_empty_arm() -> None:
    """Empty experiment treatment or control arm must raise explicitly instead of dividing by zero."""
    df = _synthetic_itt_frame()
    only_ctrl = df[df["experiment_group"] == "control"]
    with pytest.raises(ValueError, match="free_delivery"):
        compute_experiment_statistics_from_df(only_ctrl)


def test_offline_snapshot_exists_has_no_pii_and_matches_verified_kpis() -> None:
    """Offline fallback JSON must be strictly aggregate, PII/secret-free, and numerically aligned."""
    snap_path = offline_fallback.DEFAULT_SNAPSHOT_PATH
    assert snap_path.exists()
    raw_text = snap_path.read_text(encoding="utf-8")
    assert not re.search(r"C\d{5,}|O\d{6,}|neondb_owner|neon\.tech|@gmail", raw_text)

    snap = json.loads(raw_text)
    assert "experiment_analysis" in snap and "cannibalization_sensitivity" in snap["experiment_analysis"]["tests"]

    kpis = offline_fallback.offline_executive_kpis()
    night_row = kpis[kpis["day_part"] == "Night"].iloc[0]
    day_row = kpis[kpis["day_part"] == "Day"].iloc[0]
    assert int(night_row["delivered_orders"]) == 29343
    assert int(day_row["delivered_orders"]) == 144383
    assert float(night_row["total_contribution"]) == pytest.approx(-631513.43, abs=0.05)
    assert float(day_row["total_contribution"]) == pytest.approx(14030313.76, abs=0.05)

    exp = offline_fallback.offline_experiment_analysis()
    assert exp["tests"]["day_orders_p"] == pytest.approx(0.27517, abs=1e-3)
    assert exp["tests"]["day_orders_mde_80"] > 0.08


def test_offline_hourly_and_city_filtering_slice_cleanly() -> None:
    """Verify offline hourly and city slices return consistent subsets when filtered."""
    all_night = offline_fallback.offline_hourly_operations(night_only=True)
    blr_night = offline_fallback.offline_hourly_operations(cities=("Bengaluru",), night_only=True)
    assert set(all_night["hour_ist"]) == {0, 1, 2, 3}
    assert blr_night["delivered_orders"].sum() < all_night["delivered_orders"].sum()
    assert blr_night["allocated_night_store_cost"].sum() < all_night["allocated_night_store_cost"].sum()

    all_trends = offline_fallback.offline_city_daily_trends(None)
    mum_trends = offline_fallback.offline_city_daily_trends("Mumbai")
    assert mum_trends["delivered_orders"].sum() < all_trends["delivered_orders"].sum()


def test_connection_failure_returns_false_without_leaking_credentials(caplog: pytest.LogCaptureFixture) -> None:
    """Database failure must degrade cleanly without raising or logging sensitive passwords."""
    fake_secret = "s3cr3t_test_pwd_9988"
    bad_cfg = DatabaseConfig(
        host="127.0.0.1",
        port=59999,
        database="nonexistent_night_owl",
        user="test_user",
        password=fake_secret,
    )
    with caplog.at_level(logging.INFO):
        ok = check_db_connection(bad_cfg, retries=1)
    assert ok is False
    combined_logs = "\n".join(rec.getMessage() for rec in caplog.records)
    assert fake_secret not in combined_logs


def test_resilient_fetcher_outage_fallback_and_recovery(monkeypatch: pytest.MonkeyPatch) -> None:
    """Simulate Neon failure -> fallback -> automatic recovery without PySpark dependency."""
    monkeypatch.setenv("NIGHT_OWL_FORCE_OFFLINE", "false")
    fake_state: dict[str, object] = {}
    monkeypatch.setattr(data_service.st, "session_state", fake_state, raising=False)
    monkeypatch.setattr(data_service, "_probe_db_health_cached", lambda: (True, "Live OK"))
    data_service._probe_db_health_cached.clear = lambda: None  # type: ignore[attr-defined]

    def failing_live() -> str:
        raise RuntimeError("Simulated Neon TLS timeout")

    result = data_service._fetch_resilient(failing_live, lambda: "OFFLINE_DATA")
    assert result == "OFFLINE_DATA"
    assert fake_state.get("night_owl_runtime_offline") is True
    mode_after_err, _ = data_service.resolve_warehouse_mode()
    assert mode_after_err == "offline"

    # Simulate user recovery retry clearing the transient flag once DB is reachable
    fake_state.clear()
    mode_recovered, _ = data_service.resolve_warehouse_mode()
    assert mode_recovered == "live"
    assert data_service._fetch_resilient(lambda: "LIVE_DATA", lambda: "OFFLINE_DATA") == "LIVE_DATA"


def test_streamlit_modules_import_cleanly_without_pyspark(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify UI and statistical modules never require PySpark at runtime."""
    monkeypatch.setitem(sys.modules, "pyspark", None)
    import importlib

    for mod_name in (
        "src.analytics.experiment_analysis",
        "streamlit_app.services.offline_fallback",
        "streamlit_app.services.data_service",
        "streamlit_app.components.kpis",
        "streamlit_app.components.charts",
    ):
        mod = importlib.import_module(mod_name)
        assert mod is not None


def test_warm_cloud_container_stale_sys_modules_recovery(tmp_path: Path) -> None:
    """Reproduce Streamlit Cloud stale sys.modules git-pull failure and verify app.py recovers cleanly."""
    import os
    import subprocess

    repo_root = Path(__file__).resolve().parent.parent
    probe = f"""
import ast, importlib, sys, types
from pathlib import Path

root = Path({str(repo_root)!r})
sys.path.insert(0, str(root))

# Block PySpark just like Streamlit Cloud runtime
sys.modules["pyspark"] = None

# Simulate stale pre-merge modules already resident in warm worker sys.modules
stale_kpis = types.ModuleType("streamlit_app.components.kpis")
stale_kpis.__file__ = str(root / "streamlit_app" / "components" / "kpis.py")
stale_data_svc = types.ModuleType("streamlit_app.services.data_service")
stale_data_svc.__file__ = str(root / "streamlit_app" / "services" / "data_service.py")
sys.modules["streamlit_app"] = types.ModuleType("streamlit_app")
sys.modules["streamlit_app.components"] = types.ModuleType("streamlit_app.components")
sys.modules["streamlit_app.services"] = types.ModuleType("streamlit_app.services")
sys.modules["streamlit_app.components.kpis"] = stale_kpis
sys.modules["streamlit_app.services.data_service"] = stale_data_svc

# Confirm stale module lacks render_page_data_source_banner beforehand
assert not hasattr(sys.modules["streamlit_app.components.kpis"], "render_page_data_source_banner")

# Execute app.py preamble up through imports without calling Streamlit UI server
src = (root / "streamlit_app" / "app.py").read_text(encoding="utf-8")
prefix_end = src.index("css_path =")
# Stub set_page_config & caches for headless verification
ns = {{"__file__": str(root / "streamlit_app" / "app.py"), "__name__": "__main__"}}
exec(compile(src[:prefix_end], str(root / "streamlit_app" / "app.py"), "exec"), ns)

assert ns["_stale_modules_refreshed"] is True
assert callable(ns["render_page_data_source_banner"])
assert callable(ns["resolve_warehouse_mode"])
ns["_record_project_module_stamps"](root)

# Second rerun must NOT unnecessarily purge caches or modules
exec(compile(src[:prefix_end], str(root / "streamlit_app" / "app.py"), "exec"), ns)
assert ns["_stale_modules_refreshed"] is False
print("WARM_RECOVERY_OK")
"""
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc = subprocess.run(
        [sys.executable, "-B", "-c", probe],
        cwd=str(tmp_path),
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "WARM_RECOVERY_OK" in proc.stdout


def test_ui_icons_and_hygiene_coverage(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify every icon referenced across UI views resolves and `ui/` imports without PySpark."""
    import importlib
    from scripts.check_repo_hygiene import (
        PYTHON_DIRS,
        check_secrets_across_repo,
        check_streamlit_no_runtime_pyspark,
        check_ui_icons,
    )

    assert "ui" in PYTHON_DIRS
    assert check_ui_icons() == []
    assert check_streamlit_no_runtime_pyspark() == []
    assert check_secrets_across_repo() == []

    monkeypatch.setitem(sys.modules, "pyspark", None)
    for mod_name in ("ui.tokens", "ui.icons", "ui.formatters", "ui.theme", "ui.charts", "ui.components", "ui.shell"):
        assert importlib.import_module(mod_name) is not None

