# NIGHT OWL — Enterprise UI Redesign Implementation Plan

**Branch:** `feature/night-owl-ui-redesign` (from `feature/night-owl-ai-analyst` @ `e19adf5`).
**Constraint:** Visual hierarchy and styling changes only. Metric snapshot diff vs `before_ui_metric_snapshot.json` must remain byte-identical across live Neon and offline fallback.

## 1. Architecture & File Map

| Layer | Planned Files | Purpose |
|---|---|---|
| Streamlit Theme | `.streamlit/config.toml` | `base="dark"`, `#0A0E14` background, `#111721` secondary, `#E6EDF6` text, `#3B82F6` primary, `#1F2937` border, `8px` radius, `sans serif` |
| Design System (`ui/`) | `ui/tokens.py`, `ui/formatters.py`, `ui/theme.py`, `ui/assets/fonts/Inter-*.woff2` | Single source of HEX palette, WCAG soft-text pairs, Indian rupee formatting (`₹1,23,456` / `₹1.23 Cr` / `₹4.5 L`, tabular-nums CSS, Lucide inline SVG icons (`16px`/`20px`), no emojis) |
| Shared Visuals | `ui/charts.py`, `ui/components.py`, `ui/shell.py` | Shared Plotly template (`#0A0E14` transparent, `#1A2230` horiz grid, no modebar, highlight-one pattern), `page_header`, `kpi_card`, `kpi_row`, `section`, `chart`, `badge`, `data_table`, `state_*` |
| App Entry & Shims | `streamlit_app/app.py`, `streamlit_app/components/{kpis,charts}.py` | Clean title/SVG favicon (`NIGHT OWL`), sidebar navigation without emoji, global status/offline pill, keep `components/` thin shims only if needed or remove unused dead styles |
| Page Views | `streamlit_app/views/01..07_*.py` | Redesigned 7-page CFO workflow preserving every existing query & filter |
| Verification Docs | `CHANGELOG.md` | One-line visual change log grouped by page + DoD evidence |

## 2. Staged Execution Order & Gates

### Stage P0 — Foundation, Shell, Executive Overview & AI Analyst (Verify First)
1. **Tokens, Fonts & Theme (`ui/tokens.py`, `ui/formatters.py`, `ui/theme.py`, `.streamlit/config.toml`):** Self-host Inter woff2 (`400/500/600`), implement Indian currency/percent/pp/delta formatters, verify >=4.5:1 text contrast by script.
2. **Components & Charts (`ui/components.py`, `ui/charts.py`):** Implement `page_header`, `kpi_card`, `kpi_row`, `section`, `chart`, `badge`, `state_*`, `data_table` (`hide_index=True`, right-aligned numeric columns).
3. **Shell (`ui/shell.py`, `streamlit_app/app.py`):** Remove emojis, set consistent brand icon/title, sidebar warehouse badge + cache refresh, non-blocking `state_offline` banner.
4. **P1 Executive Overview (`views/01_executive_overview.py`):** 4 hero KPI cards (Net Contrib, Contrib Margin %, Orders + Night Share, Night Loss Exposure), 1-sentence dynamic Problem headline, 8/4 hourly bar vs Top 3 Recommendations, 8/4 Gross-to-Net waterfall bridge vs 4-City ranking (Hyderabad highlighted), compact Night vs Day table + Q1–Q12 drawer.
5. **P7 AI Analyst (`views/07_ai_analyst.py`):** 8/4 two-pane workspace (Chat left with evidence chips, collapsible tool payload table, limitation line; Right rail with CFO/Ops prompt pills, active warehouse/API status, missing-key env var instructions, 429 quota handling, offline notice, Deterministic Tool Inspector cleanly integrated).
- **P0 Verification Gate:** Static checks, zero UI `pyspark`, AppTest + live/offline browser verify Pages 1 & 7 before starting P1.

### Stage P1 — Core Operations & Decision Pages
1. **P2 Hourly Operations (`views/02_hourly_operations.py`):** Unified top control bar (`City` multiselect, `Store` selectbox, `Night Only` toggle, `Loss Hours Only` toggle, `Reset`), 3 KPIs (Worst Hour, Best Night Hour, Night vs Day Gap), Night-shaded hourly contribution bars + single-hue City × Hour heatmap, loss-sorted table (`Loss`/`Thin`/`Healthy` badge).
2. **P3 City & Store (`views/03_city_performance.py`):** City filter + margin % horizontal comparison w/ break-even line + compact table; hero Store Utilisation vs Contribution scatter with break-even quadrants (`Fix` / `Scale` / `Review` / `Exit`); Top loss-making stores gap-to-BE table; 16-store full ledger collapsed cleanly.
3. **P5 Scenario Simulator (`views/05_scenario_simulator.py`):** Left grouped sliders (Pricing, Cost/Staffing, Store Footprint/Volume) + presets + Reset; right Δ contribution / Δ margin / net contrib/order KPIs, explicit **Factor Bridge chart** (`Baseline -> Fee Δ -> Discount Δ -> Unit Cost Δ -> Store Fixed Δ -> Volume Δ -> Simulated`), always-visible `"Modelled, not a forecast"` block, and session-state **Saved Scenarios Compare** table.
4. **P6 Recommendations & Audit (`views/06_recommendations.py`):** ₹-sorted cards with Accept/Reject session toggles, live CFO portfolio counter (`N` accepted = `₹X`), `"How this was computed"` expanders, and monospaced Data Lineage Audit table.

### Stage P2 — Customers & Experiment Polish
1. **P4 Customers & Experiment (`views/04_customer_experiment.py`):** 3 segment summary KPI cards + 100% stacked segment bar + Night Order Frequency bar (no pie); side-by-side Experiment Arm cards + **95% Welch & Bootstrap CI whisker chart** around zero line + verdict badge (`Significant` volume lift vs `Inconclusive` Day Spillover `p = 0.2752`), visible Limitations block, Basket Trap & Delay-vs-Refund tables.

### Stage Final — Definition of Done Verification
- Diff live/offline metric snapshots against `before_ui_metric_snapshot.json` (must match 100%).
- Run `pytest` + repo hygiene (`ui/` AST & secret scan + zero `pyspark` UI imports) + WCAG contrast script.
- Capture desktop (`1440px`) and mobile (`390px`) browser screenshots across all 7 pages in Live Neon & Offline modes, populate `CHANGELOG.md`, and await user approval before committing/pushing.
