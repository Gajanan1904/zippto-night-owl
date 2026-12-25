# Data Quality Assessment Report — NIGHT OWL

**Dataset:** `zippto_night_owl_v1.1` (16 weeks: `2026-08-03` to `2026-11-22` IST)  
**Source Protection:** All files under `data/raw/` remain untouched; Silver and Gold layers are written reproducibly to `data/processed/`, `data/gold/`, and PostgreSQL.

---

## 1. Raw Inventory & Row-Count Reconciliation

| Table | Raw Rows | Unique PKs | Removed / Separated | Final Clean Rows | Status |
|---|---:|---:|---:|---:|---|
| `orders.csv` | 340,249 | 336,547 | 3,702 duplicates; 900 unique QA test; 10,005 unique refunds | **325,642** (`316,981` DELIVERED, `8,661` CANCELLED) | PASS |
| `customers.csv` | 42,000 | 42,000 | 0 | **42,000** | PASS |
| `stores.csv` | 28 | 28 | 0 | **28** (`16` night-enabled, `12` day-only) | PASS |
| `riders.csv` | 240 | 240 | 0 | **240** (60 per city) | PASS |
| `experiment_assignment.csv` | 42,000 | 42,000 | 0 | **42,000** (100% match to customers) | PASS |
| `cost_rider_by_hour.csv` | 24 | 24 | 0 | **24** (all hours `0`–`23` covered) | PASS |

---

## 2. Missing-Value Audit

- **Dimension Tables (`customers`, `stores`, `riders`, `experiment_assignment`):** `0` null values across all columns.
- **`orders.csv`:**
  - `promo_code`: `280,899` nulls (expected when no promo code applied; preserved as `NULL` rather than fabricated).
  - `delivered_minutes`: `18,921` nulls — verified `8,793` on `CANCELLED` + `10,128` on `REFUNDED` = **0 nulls on `DELIVERED` rows**.
  - All other 13 columns: `0` nulls.

---

## 3. Duplicate Order Audit (Q10)

- **Raw `orders.csv` rows:** `340,249`
- **Distinct `order_id`s:** `336,547`
- **Total duplicate rows removed:** **`3,702`** (3,702 duplicate groups, all of size 2)
  - **Identical full-row duplicates:** `1,133`
  - **Raw-conflicting duplicate `order_id`s:** `2,569` (differing across `source_system`, raw `created_at` UTC vs IST string, and/or raw `city` spelling)
  - **Post-normalization business conflicts:** **`0`** — after city standardization and IST conversion, every duplicate pair matches identically on `customer_id`, `store_id`, `rider_id`, `city_clean`, `created_at_ist`, `status`, `gmv`, `discount`, `delivery_fee`, `promo_code`, `promised_minutes`, `delivered_minutes`, and `is_test`.
  - **By status & test flag among the 3,702 removed duplicates:** `3,461` non-test `DELIVERED`, `101` non-test `CANCELLED`, `123` non-test `REFUNDED` (`3,685` non-test duplicates total), and `17` QA test duplicates (`16` `DELIVERED`, `1` `CANCELLED`).
- **Deterministic Retention Rule:** Retain `app` source over `legacy_pos`, then non-null `delivered_minutes`, then canonical raw city spelling, then lowest `raw_row_seq`.

---

## 4. Timestamp & Timezone Audit (Q11)

- **`legacy_pos` (UTC):** `102,224` raw rows (`30.04%`), all formatted as `YYYY-MM-DDTHH:MM:SSZ`. Converted explicitly from UTC to `Asia/Kolkata` (+05:30). `10,423` rows shift calendar date upon UTC->IST conversion.
- **`app` (IST):** `238,025` raw rows (`69.96%`), formatted as naive IST `YYYY-MM-DD HH:MM:SS`.
- **Boundary Test in Actual Data:** `O0236845` (`2026-10-24T18:30:00Z`) converts to exact `2026-10-25 00:00:00 IST` and is correctly classified as **Night** (`[00:00, 04:00)` IST). `0` orders appear between `04:00:00` and `05:59:59` IST.
- **Unparseable timestamps:** `0`.

---

## 5. City Standardization Audit

All `340,249` rows map cleanly (`0` unmapped) into 4 canonical cities:
- **Bengaluru:** `Bengaluru` (80,300), `bengaluru ` (11,624 — trailing space), `Bangalore` (11,578), `BLR` (11,501)
- **Mumbai:** `Mumbai` (72,839), `Bombay` (15,687), `mumbai` (15,577)
- **Gurugram:** `Gurugram` (42,640), `Gurgaon` (9,228), `gurugram` (9,088)
- **Hyderabad:** `Hyderabad` (42,111), `hyderabad ` (9,041 — trailing space), `Hyd` (9,035)

---

## 6. Test Transactions, Foreign Keys & Refund Linkage

- **QA Test Orders (`is_test = TRUE`):** `917` raw rows (`900` unique `T*` order IDs, all by `C_TEST_QA` with `gmv = 1.00`) isolated into `staging.etl_exceptions` and excluded from analytics.
- **Foreign Keys (after test exclusion):** `0` orphan `customer_id`, `0` orphan `store_id`, `0` orphan `rider_id`, and `0` city mismatches across orders vs customer/store/rider dimensions.
- **Refund Linkage:** `10,005` unique `REFUNDED` rows (`gmv < 0`, `-R` suffix) link 1-to-1 to `DELIVERED` orders (`66` full, `9,939` partial, `0` orphans). `4,303` refunds occurred in a different day/night window than their original order and `33` pre-launch orders were refunded post-launch — proving why attributing refunds to the **original order's timestamp and city** is mandatory.
