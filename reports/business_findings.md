# Business Findings & Responsible AI Verification — NIGHT OWL

---

## 1. Consolidated Summary of Twelve Mandatory Business Questions

*(All figures computed from cleaned PostgreSQL tables and reconciled against PySpark Gold Parquet outputs; business scope = `DELIVERED`, non-test, deduplicated orders in IST.)*

| # | Question | Verified Result | Validation / Scope |
|---|---|---|---|
| **Q1** | Total delivered orders (16 weeks) | **`316,981`** | Excludes `3,702` dups, `900` test orders, `8,661` cancelled, `10,005` refund rows |
| **Q2** | Net GMV by city since launch (ranked) | **#1 Bengaluru** `₹32,123,771.74` · **#2 Mumbai** `₹29,164,027.49` · **#3 Gurugram** `₹17,017,372.66` · **#4 Hyderabad** `₹16,815,852.52` | Gross GMV minus refunds linked to original order timestamp & city |
| **Q3** | Night order share since launch | **`16.89%`** (`29,343` night / `173,726` total) | `[00:00, 04:00)` IST on/after `2026-09-28 00:00:00 IST` |
| **Q4** | Average order value (GMV) since launch | **Night:** `₹475.08` · **Day:** `₹575.30` | Night baskets are ₹100.22 (-17.4%) smaller than Day |
| **Q5** | On-time delivery % since launch | **Night:** `80.31%` (15m SLA) · **Day:** `66.58%` (10m SLA) | `delivered_minutes <= promised_minutes` |
| **Q6** | Contribution margin per order since launch | **Night:** **`-₹21.52/order`** (`-₹631,513.43` total across `29,343` orders incl. `896` store-nights = `₹2,060,800` fixed) · **Day:** **`+₹97.17/order`** (`+₹14,030,313.76` total) | Variable contribution is `+₹48.71/order` at night; fixed store cost drives loss |
| **Q7** | Worst city for night contribution / order | **#1 Worst Hyderabad** `-₹52.14` · **#2 Gurugram** `-₹50.65` · **#3 Mumbai** `-₹9.41` · **#4 Bengaluru** `-₹1.77` | Each city has 4 night stores × 56 nights = `224` store-nights (`₹515,200` fixed) |
| **Q8** | Night repeat rate (≥2 night orders) | **`85.72%`** (`7,687` of `8,968` night-active customers) | Strong habit stickiness among adopters |
| **Q9** | Refund rate (refunded GMV % of GMV) | **Night:** `2.72%` (`₹378,998`) · **Day:** `1.81%` (`₹1,503,783`) | 50% higher refund exposure at night (original timestamp attribution) |
| **Q10** | Duplicate order rows removed | **`3,702`** (`1,133` exact + `2,569` raw-conflicting) | `0` business conflicts after city + IST normalization (`3,685` non-test + `17` test) |
| **Q11** | Raw rows stamped in UTC | **`102,224`** (`30.04%` of `340,249` raw rows) | Verified from `source_system = 'legacy_pos'` & ISO `Z` suffix |
| **Q12** | Free-delivery experiment (ITT) | **Free:** `0.7467` orders/user (`21,098` users) · **Control:** `0.6501` (`20,902` users) · **Lift: `+14.86%`** | Welch `t = 6.39`, `p = 1.66e-10`; Welch/Bootstrap 95% CI `[+0.0670, +0.1262]` / `[+0.0678, +0.1257]`; full `42,000`-user ITT denominator |

---

## 2. Five Data-Verified Advanced Business Insights

### Insight 1: Store Utilization Asymmetry — Hyderabad & Gurugram Drive 83.8% of Night Losses While `SBEN01` Is Already Profitable
- **Observation & Calculation:** Every night order generates positive variable contribution (`+₹48.71/order`), so break-even requires `₹2,300 / ₹48.71 = 47.2` orders per store-night. Bengaluru averages `44.96` orders/store-night (`SBEN01` reaches `46.21/night` and turns **`+₹636.62` net positive**!), whereas Hyderabad (`22.59/night`, `-₹263,896`) and Gurugram (`23.39/night`, `-₹265,380`) operate below half of break-even and generate **83.8%** (`-₹529,276`) of total `-₹631,513` night losses.
- **Recommended Action:** Consolidate Hyderabad and Gurugram from 4 night-enabled stores to 2 central hub stores each (saving `₹515,200` per 8 weeks).
- **Limitation:** Store catchment radius / distance coordinates are unavailable; delivery SLA impact must be piloted before permanent closure.

### Insight 2: The Free-Delivery Margin Paradox — Statistically Significant Order Lift (`+14.86%`) That Destroyed `₹255,349` in Variable Contribution
- **Observation & Calculation:** `free_delivery` increased night orders/user by `+14.86%` (`+0.0966` orders/user, Welch `t = 6.39`, `p = 1.66e-10`, Welch 95% CI `[+0.0670, +0.1262]`, 2,000-rep bootstrap 95% CI `[+0.0678, +0.1257]`, MDE `±0.0423`). On daytime activity, `free_delivery` averaged `3.4539` day orders/user vs `3.4213` in `control` (`+0.0326`, Welch `t = 1.09`, `p = 0.2752`, Welch 95% CI `[-0.0260, +0.0912]`, 2,000-rep bootstrap 95% CI `[-0.0253, +0.0893]`, 80%-power MDE `±0.0838` or `±2.45%` of control mean). Note carefully: a non-significant result (`p = 0.275`) does **not** prove exact zero day-order cannibalization; rather, the 95% CI indicates no statistically detectable shift beyond `±2.5%` and bounds any plausible negative spillover at `-0.026` day orders/user (`< 0.8%` of day volume). Meanwhile, waiving the `₹25` delivery fee cut average variable contribution per order from **`+₹61.99`** (`control`) to **`+₹37.26`** (`free_delivery`), reducing total variable contribution by **`-₹255,349`** (`₹27.82` vs `₹40.30` per assigned user, `p = 5.50e-48`, Welch 95% CI `[-₹14.16, -₹10.80]`, 2,000-rep bootstrap 95% CI `[-₹14.05, -₹10.84]`).
- **Recommended Action:** Replace blanket `₹0` delivery fee with a `₹25` fee or conditional free delivery (`MOV ≥ ₹499`). At `control` unit economics (`+₹61.99/order`), break-even drops to `37.1` orders/store-night—making both Bengaluru (`45.0/night`) and Mumbai (`40.1/night`) immediately profitable.
- **Limitation:** Only `₹0` vs `₹25` was tested (intermediate `MOV` demand elasticity is unobserved), and no day-cannibalization equivalence margin was pre-registered prior to assignment (illustratory post-hoc TOST sensitivity rejects `±0.10` shifts at `p = 0.0121` with `91.7%` power, but does not establish equivalence at a tighter `±0.05` margin where power is `38.7%`, `TOST p = 0.281`).

### Insight 3: The Sub-₹296 Basket Trap & Promo Stacking (`33.3%` Negative-Margin Orders)
- **Observation & Calculation:** With `₹58` rider cost + `₹7` packaging (`₹65` variable cost) and `22%` goods margin, a `₹0`-delivery-fee order requires `(GMV − Discount) ≥ ₹295.45` just to break even on variable costs. Overall, **`3,992` night orders (`13.60%`)** had negative variable contribution before any fixed store cost—and **`3,545` (`88.8%`)** of those occurred in `free_delivery`, peaking at **`33.3%` (`945 / 2,837`)** when `free_delivery` stacked with `NIGHT15`.
- **Recommended Action:** Prohibit `NIGHT15` stacking with waived delivery fees and enforce a `₹300` minimum cart value for night promotions.

### Insight 4: Late-Night Volume Cliff (`02:00–03:59` = `28.2%` of Orders) Without Margin Degradation
- **Observation & Calculation:** Variable contribution per order is essentially flat across night hours (`₹48.85` at `00:00`, `₹48.20` at `01:00`, `₹48.93` at `02:00`, `₹49.24` at `03:00`). However, volume drops sharply after `01:59`: `03:00–03:59` averages just `3.3` orders per store-hour (`2,963` total orders = `10.1%`), and `55` of `3,584` store-night-hours see zero orders.
- **Recommended Action:** Audit whether the `₹2,300` store-night cost scales by active shift hours; if hourly labor/utilities are variable, trim `02:00–04:00` staffing in Tier-2 cities.

### Insight 5: Strong Habit Retention (`85.72%`) & Refuted Late-Delivery Refund Hypothesis
- **Observation & Calculation:** `7,740` (`86.3%`) of night buyers are omni-temporal `Night + Day` users (averaging `3.98` day orders + `3.27` night orders), while `1,228` `Night-Only` users migrated from low pre-launch activity (`1.22` -> `3.27` orders). Although night refund GMV (`2.72%`) exceeds day (`1.81%`) by `50%`, late night deliveries do **not** have higher refund rates (`4.40%` refunded among late orders vs `4.68%` among on-time orders).
- **Recommended Action:** Target `Night-Only` users with day cross-sell campaigns and investigate night SKU availability / cold-chain packing rather than delivery speed.

---

## 3. Responsible AI Usage & Error Detection Log

| Area | AI Contribution | Verification Method | Result |
|---|---|---|---|
| **Hypothesis Generation** | Suggested evaluating late-delivery SLA failure as primary driver of elevated night refunds (`2.72%` vs `1.81%`). | Executed SQL/Python cross-tab of `is_on_time` vs `refunded_orders` and `refund_gmv_pct` (`discovery.py`). | **AI Hypothesis Refuted:** Delayed orders had `4.40%` refund order rate vs `4.68%` on-time (`2.74%` vs `2.71%` GMV). Saved ops from misallocating budget to faster night SLAs when 80.3% are already on time. |
| **SQL & ETL Drafting** | Generated initial timestamp/refund query templates. | Tested against edge cases (`O0236845` at `18:30Z` -> `00:00 IST`) and `REFUNDED` timestamp drift. | Caught naive `REFUNDED` timestamp grouping error (`4,303` refunds cross day/night boundaries) and enforced original-order attribution. |
| **Executive Summaries & Q&A** | Grounded formatting via `src/insights/ai_narrative.py` and the 9-tool read-only AI Analyst (`src/ai/`). | Pre-flight PII/SQL guardrails (`guardrails.py`), allowlisted tool outputs only, and numeric reconciliation against PostgreSQL. | 100% numeric consistency across SQL, Spark Parquet, Streamlit, AI Analyst, and CFO Memo. |
