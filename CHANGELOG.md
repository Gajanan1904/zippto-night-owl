# CHANGELOG — NIGHT OWL Enterprise UI Redesign

Visual-layer redesign on `feature/night-owl-ui-redesign` (branched from `feature/night-owl-ai-analyst` at `e19adf5`). Every SQL query, analytics function, warehouse table, AI tool schema, offline demo snapshot, and deterministic calculation remained untouched.

---

## Stage P0 — Foundation, App Shell, Executive Overview & AI Analyst

### Design System & Theme (`ui/`, `.streamlit/config.toml`)
- Replaced legacy slate `.streamlit/config.toml` colors with canonical dark tokens (`#0A0E14` canvas, `#111721` surface, `#0D1219` sidebar, `#3B82F6` primary, `#E6EDF6` ink, `8px` radius).
- Added self-hosted Inter font (`400` / `500` / `600` `.woff2`) with CSS `tabular-nums` alignment on all KPIs and tables in `ui/theme.py`.
- Centralized dark color tokens and automated WCAG 2.1 `>= 4.5:1` contrast verification (`verify_palette_contrast()`) in `ui/tokens.py`, enforcing `--neg-soft` (`#F87171`) and `--ai-soft` (`#A78BFA`) on text.
- Implemented Indian currency/percent/pp/count formatting helpers (`inr`, `count_ind`, `pct`, `pp`, `delta`) in `ui/formatters.py` with leading negative signs (`-₹6.32 L`, `-₹21.52`) and zero parentheses.
- Replaced all Unicode emojis with inline Lucide-compatible stroke SVG icons (`16px` / `20px`) and custom brand favicon SVG in `ui/icons.py`.
- Built shared layout primitives (`page_header`, `kpi_card`, `kpi_row`, `section`, `chart`, `badge`, `data_table`, `state_loading`, `state_empty`, `state_error`, `state_offline`) with line-flattened `_render_html()` in `ui/components.py`.
- Registered a single dark Plotly template (`night_owl` transparent canvas, `#1A2230` horizontal gridlines, `displayModeBar=False`, top-right horizontal legends, takeaway captions) in `ui/charts.py`.

### App Shell & Sidebar (`streamlit_app/app.py`, `ui/shell.py`)
- Replaced all sidebar nav, title, and favicon emojis with semantic Material symbols, brand wordmark, and vector SVG favicon.
- Added unified sidebar warehouse status indicator (`Live · Neon Warehouse` vs `Offline Snapshot`) and cache refresh control (`Refresh cached metrics` / `Retry live connection`).
- Added persistent non-blocking `Offline snapshot mode` banner (`y = 64px` below Streamlit top bar) preserving aggregate fallback visibility without faking live connectivity.

### Page 1 — Executive Overview (`streamlit_app/views/01_executive_overview.py`)
- Replaced 10 scattered `st.metric` cards across 3 rows with 4 hierarchical KPI cards (`Net Night Contribution`, `Night Contribution Margin`, `Night Delivered Orders`, `Night Loss Exposure`) with meaning sublines.
- Added a full-width dynamic one-sentence **Core Financial Diagnosis** callout highlighting `00:00–03:59 IST` loss concentration (`-₹6,31,514`).
- Paired the 24-hour contribution bar chart (crimson loss bars, shaded `00–03 IST` night band) alongside the Top 3 P0 Recommendations linking directly to `Recommendations & Audit`.
- Paired the Gross-to-Net Night Contribution Waterfall beside the 4-city unit-margin comparison highlighting Hyderabad (`-₹52.14/order`) with the 12-question SQL Inspector collapsed below.

### Page 7 — AI Analyst (`streamlit_app/views/07_ai_analyst.py`)
- Redesigned into an 8/4 two-pane workspace separating the conversational transcript cleanly from the CFO/Ops prompt pills and live runtime status rail.
- Upgraded assistant turns to display structured answer narrative, expandable verified tool-evidence chips/tables, explicit data-limitation notes, and unverified-answer refusal labeling.
- Surfaced explicit states for missing `GEMINI_API_KEY` (naming env var without leaking secrets), HTTP `429` quota/rate errors, offline deterministic fallback notice, and integrated Deterministic Tool Inspector.

---

## Stage P1 — Hourly, City & Store, Scenario Simulator & Recommendations

### Page 2 — Hourly Operations (`streamlit_app/views/02_hourly_operations.py`)
- Added a unified two-row control bar (`Cities`, `Stores`, untruncated `Night hours only (00–03)`, `Loss hours only`, `Reset`) with `state_empty(...)` recovery guidance when filters match zero hours.
- Replaced bare metrics with 3 semantic KPI cards (`Worst Hour`, `Best Hour`, `Night vs Day Margin Gap`).
- Paired the night-shaded hourly contribution bar chart with a single-hue blue sequential `City × Hour` heatmap (replacing the legacy rainbow `Tealgrn` scale).
- Sorted the hourly unit economics table ascending by loss contribution with pinned `Hour (IST)`, `Flag` badge (`Loss` / `Thin` / `Healthy`), and collapsed `Zero-order store-night-hour gaps` expander.

### Page 3 — City & Store Performance (`streamlit_app/views/03_city_performance.py`)
- Added `st.pills` `Focus city` selector (`Reset` + mobile wrapping) with conditional 4-KPI city summary cards when focused.
- Paired the horizontal Night Margin % city bar chart (with `0%` break-even line and centered interior labels on wide negative bars) alongside the Night vs Day City Scorecard table.
- Elevated the 16-store utilisation vs contribution scatter (`47.2` orders/store-night break-even vertical threshold, `Scale / Review / Fix / Exit` quadrant labels, `SBEN01` highlighted) as the page hero visual.
- Added prioritized Top-10 Underperforming Stores table with Gap to Break-Even above the collapsed searchable 16-store ledger and daily trend expanders.

### Page 5 — Scenario Simulator (`streamlit_app/views/05_scenario_simulator.py`)
- Structured a 40/60 control/result layout grouping sliders cleanly under `PRICING & PROMO`, `DELIVERY COST & STAFFING`, and `STORE FOOTPRINT & VOLUME` plus `Reset` (`on_click` callback resetting preset + scope).
- Added 3 baseline-vs-simulated KPI cards (`Simulated Net Contribution`, `Simulated Net Margin`, `Simulated Contrib / Order`) and an exact telescoping `Contribution bridge` waterfall chart.
- Added an always-visible `"Assumptions and limits · Modelled, not a forecast"` callout noting linear unit math and fixed demand unless varied explicitly.
- Added session-state `Save scenario` comparison table and an 8-line Indian-formatted `Baseline vs modelled P&L ledger`.

### Page 6 — Recommendations & Audit (`streamlit_app/views/06_recommendations.py`)
- Sorted action cards descending by verified 8-week `₹` lever scope with live session `Pending / Accepted / Rejected` segmented controls driving a 3-KPI portfolio rollout counter.
- Added direct `st.page_link` evidence buttons and `"How this was computed & analytical caveats"` expanders per card.
- Elevated full-width `Impact vs operational effort` scatter above the full-width 6-stage `ETL pipeline & warehouse audit log` trust surface table.

---

## Stage P2 — Customers & Experiment, Legacy Cleanup & Responsive Fixes

### Page 4 — Customers & Experiment (`streamlit_app/views/04_customer_experiment.py`)
- Built side-by-side **Control Arm (`₹25 Delivery Fee`)** vs **Free Delivery Arm (`₹0 Delivery Fee`)** comparison cards retaining all `42,000` ITT assigned users in denominators.
- Rendered 4 statistical verdict KPI cards explicitly marking `Night Conversion` (`p = 0.377`) and `Daytime Spillover` (`p = 0.275`) as `"No measurable lift"` / `"Inconclusive"` per `p >= 0.05` discipline.
- Replaced bare two-bar experiment means comparisons with dual pure-unit horizontal **95% Welch & Bootstrap Confidence Interval whisker plots** (`Orders / User` and `Var Contrib / User ₹`) around vertical zero lines.
- Surfaced an always-visible `"Experiment scope, limitations & statistical caveats"` callout explicitly distinguishing `p = 0.275` non-significance from zero-cannibalisation proof alongside post-hoc TOST & power sensitivity expanders.
- Paired city-filtered (`st.pills`) 3-card Segment KPIs (`Night + Day`, `Night-Only`, `Non-Night Assigned Base`), a `100%` horizontal stacked customer overlap bar (no pie charts), and the 8-week Night Order Frequency Distribution chart cleanly labeled by schema cohort grain.
- Replaced legacy raw dataframes on Promo-Stacking Trap (`33.3%` negative variable margin at `₹0` fee + `NIGHT15`) and Delay-vs-Refund Hypothesis Testing with right-aligned Indian-formatted tables.

### Legacy Cleanup & Responsive Verification (`streamlit_app/components/`, `streamlit_app/assets/`, `ui/theme.py`)
- Converted `streamlit_app/components/kpis.py` and `streamlit_app/components/charts.py` into clean backward-compatible shims delegating strictly to `ui/` tokens, formatters, components, and Plotly template while preserving CI recovery import contracts.
- Cleared obsolete translucent dark-slate and `st.metric` CSS rules from `streamlit_app/assets/style.css` without breaking cloud container cache-recovery paths.
- Fixed mobile (`<= 640px`) `.block-container` top clearance (`64px`) below Streamlit's `60px` header bar and enabled responsive pill wrapping across `390px` viewports.
