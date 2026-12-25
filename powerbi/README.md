# Power BI Executive Dashboard — NIGHT OWL CFO Pack

This guide documents the 6-page Power BI Desktop (`2.161.851.0`+) CFO dashboard backed directly by PostgreSQL `reporting.*` views.

---

## 1. PostgreSQL Connection Instructions

1. Ensure the ETL pipeline has completed (`python run_pipeline.py`) so all `reporting.*` views exist in database `zippto_night_owl`.
2. Open **Power BI Desktop** -> **Get Data** -> **Database** -> **PostgreSQL database**.
3. Enter:
   - **Server:** `localhost:5432`
   - **Database:** `zippto_night_owl`
   - **Data Connectivity Mode:** **Import** (recommended for sub-second interactive filtering across 173k+ post-launch rows; DirectQuery supported for live refreshes).
4. Load these reporting views and dimension tables:
   - `reporting.v_executive_kpis`
   - `reporting.v_hourly_night_operations`
   - `reporting.v_city_performance`
   - `reporting.v_store_night_utilization`
   - `reporting.v_customer_cohort_summary`
   - `reporting.v_experiment_itt`
   - `reporting.v_unit_economics_waterfall`
   - `reporting.v_daily_night_vs_day_trends`
   - `analytics.stores` (optional dimension for store-level slicers)

*(Note: Power BI Desktop versions since Dec 2019 include Npgsql natively; no manual driver install is needed on modern Windows 11 builds. In Power BI Model view, link a shared `City` dimension table to `v_daily_night_vs_day_trends[city]` and `v_store_night_utilization[city]` and a shared `Date` dimension to `order_date_ist` / `night_date` so slicers filter variable and fixed store costs simultaneously.)*

---

## 2. Explicit DAX Measures Library

Create a dedicated `_Measures` table so business logic is centralized and never duplicated across visuals:

```dax
-- Order & Volume Measures
Delivered Orders = SUM('v_daily_night_vs_day_trends'[delivered_orders])

Night Orders =
CALCULATE(
    [Delivered Orders],
    'v_daily_night_vs_day_trends'[is_night] = TRUE(),
    'v_daily_night_vs_day_trends'[since_launch] = TRUE()
)

Day Orders Since Launch =
CALCULATE(
    [Delivered Orders],
    'v_daily_night_vs_day_trends'[is_night] = FALSE(),
    'v_daily_night_vs_day_trends'[since_launch] = TRUE()
)

Night Order Share % =
DIVIDE(
    [Night Orders],
    CALCULATE([Delivered Orders], 'v_daily_night_vs_day_trends'[since_launch] = TRUE()),
    0
)

-- Revenue & GMV Measures
Gross GMV = SUM('v_daily_night_vs_day_trends'[gross_gmv])
Refunded GMV = SUM('v_daily_night_vs_day_trends'[refunded_gmv])
Net GMV = SUM('v_daily_night_vs_day_trends'[net_gmv])
Net Revenue = SUM('v_daily_night_vs_day_trends'[net_revenue])
AOV (INR) = DIVIDE([Gross GMV], [Delivered Orders], 0)
Refund Rate % = DIVIDE([Refunded GMV], [Gross GMV], 0)

-- Cost & Contribution Measures (Including Zero-Order Store-Nights!)
Variable Contribution = SUM('v_daily_night_vs_day_trends'[variable_contribution])

Night Store Fixed Cost =
SUM('v_store_night_utilization'[night_store_fixed_cost])

Total Night Contribution =
CALCULATE([Variable Contribution], 'v_daily_night_vs_day_trends'[is_night] = TRUE(), 'v_daily_night_vs_day_trends'[since_launch] = TRUE())
    - [Night Store Fixed Cost]

Night Contribution Per Order =
DIVIDE([Total Night Contribution], [Night Orders], 0)

Day Contribution Per Order =
DIVIDE(
    CALCULATE([Variable Contribution], 'v_daily_night_vs_day_trends'[is_night] = FALSE(), 'v_daily_night_vs_day_trends'[since_launch] = TRUE()),
    [Day Orders Since Launch],
    0
)

-- Operational Quality
On-Time % =
DIVIDE(
    SUM('v_daily_night_vs_day_trends'[on_time_orders]),
    [Delivered Orders],
    0
)

-- Experiment ITT Measures
ITT Orders Per Assigned User =
DIVIDE(
    SUM('v_experiment_itt'[night_orders]),
    SUM('v_experiment_itt'[assigned_users]),
    0
)

Experiment Lift % =
VAR FreeRate = CALCULATE([ITT Orders Per Assigned User], 'v_experiment_itt'[experiment_group] = "free_delivery")
VAR CtrlRate = CALCULATE([ITT Orders Per Assigned User], 'v_experiment_itt'[experiment_group] = "control")
RETURN DIVIDE(FreeRate - CtrlRate, CtrlRate, 0)
```

---

## 3. Six-Page Dashboard Specification

### Page 1: Executive Summary (CFO Headline)
- **KPI Cards:** Total Delivered Orders (16w: `316,981`), Night Order Share (`16.89%`), Night Net GMV (`₹13.56M`), Night Contribution (`-₹631,513` / `-₹21.52/order`), Day Contribution (`+₹14.03M` / `+₹97.17/order`), Night Repeat Rate (`85.72%`).
- **Visuals:**
  1. Clustered Bar: Night vs. Day Contribution/Order and On-Time %.
  2. Waterfall Chart (`v_unit_economics_waterfall`): Night Goods Margin + Delivery Fees − Rider Cost − Packaging − Store Fixed Cost = Total Contribution.
  3. Narrative Callout Box: Distinguishes **Observed Historical Results** from **Simulated Turnaround Potential**.
- **Slicers:** `City`, `Week Number`, `Day Part`.

### Page 2: Night Operations (00:00–03:59 IST)
- **Visuals:**
  1. Combo Bar + Line Chart (`v_hourly_night_operations`): Orders by Hour (`0–3`) vs Variable Contribution/Order & On-Time %.
  2. Matrix Heatmap: `City` × `Hour (0–3)` showing Order Volume and Variable Contribution.
  3. Store-Night Utilization Table (`v_store_night_utilization`): Daily `night_orders` vs `2,300` fixed cost, highlighting low-volume store-nights.

### Page 3: City Intelligence
- **Visuals:**
  1. Horizontal Bar (`v_city_performance`, sorted ascending by `contribution_per_order`): Hyderabad (`-₹52.14`), Gurugram (`-₹50.65`), Mumbai (`-₹9.41`), Bengaluru (`-₹1.77`).
  2. Ranked Net GMV Bar (`Q2`): Bengaluru `#1` -> Mumbai `#2` -> Gurugram `#3` -> Hyderabad `#4`.
  3. Scatter Plot: Store Avg Orders/Night vs Net Contribution/Order (`SBEN01` crosses break-even at `46.2/night`).

### Page 4: Customer Intelligence
- **Visuals:**
  1. Stacked Bar (`v_customer_cohort_summary`): Customer Segments (`Day Only`, `Night + Day`, `Inactive`, `Night Only`).
  2. Frequency Histogram (`analytics.customer_metrics`): Night order count buckets (`1` through `11`).
  3. KPI Callouts: `85.72%` repeat rate; `86.3%` of night buyers are omni-temporal `Night + Day` users.

### Page 5: Experiment Analysis (Intention-to-Treat)
- **Visuals:**
  1. Clustered Comparison (`v_experiment_itt`): Assigned Users (`21,098` vs `20,902`), Orders/User (`0.7467` vs `0.6501`, `+14.86%` lift), Conversion (`21.53%` vs `21.17%`).
  2. Margin Paradox Chart: Variable Contribution/Assigned User (`₹27.82` Free Delivery vs `₹40.30` Control) showing `-₹255,349` contribution loss despite `+14.86%` order lift.

### Page 6: Cost & Unit Economics
- **Visuals:**
  1. Stacked Cost Composition per Order (Night vs Day): Goods Margin vs Delivery Fee vs Rider Cost (`₹58` vs `₹34–₹42`) vs Packaging (`₹7`) vs Allocated Store Fixed Cost (`₹70.23/order` avg at current scale).
  2. Basket Margin Risk Table: Orders with `Variable Contribution < 0` (`3,992` night orders, `33.3%` when stacking `free_delivery + NIGHT15`).

---

## 4. PostgreSQL Cross-Verification Checklist
- Verify Power BI `Night Total Contribution` equals `SELECT total_contribution FROM reporting.v_executive_kpis WHERE day_part = 'Night';` (`-₹631,513.43`).
- Verify Power BI `Night Store Fixed Cost` equals `SELECT SUM(night_store_fixed_cost) FROM analytics.store_night_economics;` (`₹2,060,800.00`).
- Verify Power BI `Experiment Lift %` equals `14.86%` from `reporting.v_experiment_itt`.
