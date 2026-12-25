# Business Rules & Analytical Assumptions

Every metric in NIGHT OWL adheres to the explicit rules observed in `data/raw/questions.md`, `data/raw/cost_sheet.json`, `data/raw/cost_rider_by_hour.csv`, and verified source data inspection.

## 1. Timezone & Temporal Boundaries

- **Canonical Timezone:** India Standard Time (`Asia/Kolkata`, UTC+05:30).
- **Source Timestamp Rules:**
  - `source_system = 'app'` (`238,025` raw rows): Stored without timezone suffix in `YYYY-MM-DD HH:MM:SS` format; already in IST.
  - `source_system = 'legacy_pos'` (`102,224` raw rows): Stored in UTC ISO-8601 `YYYY-MM-DDTHH:MM:SSZ`; explicitly converted from UTC to `Asia/Kolkata` (+05:30).
- **Night Window Definition:** Half-open interval `[00:00:00, 04:00:00)` IST (`EXTRACT(HOUR FROM created_at_ist) IN (0, 1, 2, 3)`).
  - An order at `00:00:00` IST (`O0236845`, raw `2026-10-24T18:30:00Z`) is classified as **Night** on `2026-10-25`.
  - An order at `04:00:00` IST would be classified as **Day** (`0` orders observed in `[04:00, 06:00)`).
- **Launch Date Cutoff:** `2026-09-28 00:00:00 IST` (Week 9 Monday through Week 16 Sunday `2026-11-22 23:59:59 IST` = 56 calendar nights).

## 2. Cleaning & Deduplication Rules

- **City Standardization:** Trim leading/trailing whitespace and case-fold via controlled lookup (`bangalore`/`blr`/`bengaluru` -> `Bengaluru`, `bombay`/`mumbai` -> `Mumbai`, `gurgaon`/`gurugram` -> `Gurugram`, `hyd`/`hyderabad` -> `Hyderabad`).
- **Deterministic Deduplication:** Raw `orders.csv` contains `3,702` duplicate `order_id` rows (`1,133` exact full-row duplicates and `2,569` cross-system / spelling variants). After normalizing `city` and converting `created_at` to IST, `0` duplicate groups disagree on any business attribute (`customer_id`, `store_id`, `rider_id`, `city_clean`, `created_at_ist`, `status`, `gmv`, `discount`, `delivery_fee`, `promo_code`, `promised_minutes`, `delivered_minutes`, `is_test`). Deterministic tie-breaking retains `app` over `legacy_pos` (and canonical spelling if same source) via `ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY CASE WHEN source_system='app' THEN 0 ELSE 1 END, raw_order_seq)`.
- **Test Order Exclusion:** Rows with `is_test = TRUE` (`917` raw / `900` unique `order_id`s, all placed by `C_TEST_QA` with prefix `T` and `gmv = 1.00`) are isolated into the audit exception report and excluded from all analytical and business calculations.
- **Delivered-Only Analysis Scope:** Cancelled orders (`8,661` unique non-test) are retained in `clean_orders` with `status = 'CANCELLED'` for operational auditing, while all business KPIs (orders, GMV, AOV, on-time %, contribution margin, repeat rate, experiment lift) filter to `status = 'DELIVERED'` unless explicitly noted.

## 3. Refund Linkage & Attribution

- Refund rows (`status = 'REFUNDED'`, `gmv < 0`, `order_id` ending in `-R`) represent post-delivery refund adjustments (`10,005` unique non-test rows after removing `123` duplicates).
- Each refund row's base `order_id` (`REGEXP_REPLACE(order_id, '-R$', '')`) links 1-to-1 to a clean `DELIVERED` order (`0` orphans).
- Because refund timestamps always occur after the original delivery (`4,303` cross night/day boundaries and `33` cross the `2026-09-28` launch cutoff), refunds are **strictly attributed to the original order's `created_at_ist` (night/day and since-launch classification) and `city_clean`**.

## 4. Financial & Unit Economics Formulas

Per `cost_sheet.json` and `cost_rider_by_hour.csv`:
- **Net Revenue (per delivered order):**
  `net_revenue = 0.22 * (gmv - discount) + delivery_fee`
- **Variable Costs (per delivered order):**
  - `rider_cost`: Lookup by `hour_ist` (`₹58` for hours `0–3`; `₹42` for `4–5, 22–23`; `₹34` for `6–21`).
  - `packaging_cost`: `₹7.00` per delivered order.
- **Fixed Night Store Cost:**
  - `₹2,300.00` per night per `night_enabled = TRUE` store (`16` stores × `56` nights = `896` store-nights = `₹2,060,800.00` total since launch).
  - Applied **exclusively to night operations (`00:00–04:00 IST`) since launch**, using a complete calendar grid (`stores WHERE night_enabled = TRUE` × `56 dates`) so zero-order store-nights are always included in aggregate and city/store totals even if a store records zero orders on a given night.
  - Day orders receive `₹0.00` night store fixed cost.
- **Contribution Margin:**
  - `variable_contribution = net_revenue - rider_cost - packaging_cost`
  - `total_night_contribution = SUM(variable_contribution_night) - SUM(night_store_fixed_cost)`
  - `contribution_per_order = total_contribution / delivered_orders`
  - Note: Contribution margin excludes unprovided corporate overhead (tech, central marketing, day dark-store rent) and should not be labeled net GAAP profit.
  - **Refund Sensitivity:** Standard Q6 follows the explicit `cost_sheet.json` formula above; refund-adjusted net revenue (`0.22 * (gmv - discount - refunded_gmv) + delivery_fee`) is additionally tracked separately to expose refund leakage.

## 5. Experimentation Rules (Intention-to-Treat)

- Every customer in `customers.csv` (`42,000`) appears exactly once in `experiment_assignment.csv`, assigned on `2026-09-28` (`free_delivery`: `21,098`; `control`: `20,902`).
- **Intention-to-Treat (ITT):** Denominator is **all assigned users** in each group (including customers with zero night orders), preventing survivorship/selection bias.
- **Statistical Inference:** Two-sample Welch's t-test (`equal_var=False`) with Welch-Satterthwaite degrees of freedom and `2,000`-replicate stratified percentile bootstrap 95% confidence intervals (`seed=42`) for orders and contribution per assigned user, plus a two-proportion z-test for conversion (`%` placing ≥1 night order) and 80%-power Minimum Detectable Effect (MDE) checks. Because no equivalence margin was pre-registered prior to assignment, any day-order TOST checks (`±0.05` / `±0.10` day orders/user) are reported strictly as exploratory post-hoc sensitivity bounds rather than confirmatory equivalence claims.
- **Simulator Guardrail & Precision Reconciliation:** The Scenario Simulator clearly separates **Observed Historical Metrics**, **User-Defined Assumptions**, and **Modelled Estimates**. Because price elasticity is not directly estimated across continuous fee levels (only ₹0 vs ₹25 was tested in the experiment), delivery-fee changes in the simulator keep order volume fixed unless the user explicitly adjusts an assumed demand volume slider.
  - *AOV Rounding Note (Combined CFO Turnaround):* `tools.py` evaluates scenarios using full-precision `baseline.aov` (`₹475.07597` across `29,343` orders → **`+₹315,236.64`**), whereas the Streamlit Page 5 interactive AOV slider rounds its initial widget value to 2 decimal places (`₹475.08` → `29,343 × 0.22 × +₹0.00403 = +₹26.00`, giving `+₹315,262.64` displayed as **`+₹315,263`**). Both outputs are mathematically identical to `0.008%` (`₹26.00` over `₹3.1M` net revenue).
