# Preliminary & Verified Data Dictionary — Zippto Night Owl (v1.1)

All metadata below was verified directly against the extracted source files in `data/raw/`.

## 1. Source Inventory

| File | Size (bytes) | Rows | Primary Key | Notes |
|---|---:|---:|---|---|
| `orders.csv` | 36,922,116 | 340,249 | `order_id` (after dedup) | 16 weeks starting 2026-08-03; contains duplicates, UTC+IST mixed timestamps, city variants, test rows, refunds |
| `customers.csv` | 1,172,579 | 42,000 | `customer_id` | Clean dimension across 4 cities |
| `stores.csv` | 628 | 28 | `store_id` | 7 stores per city (4 `night_enabled=True`, 3 `False`) |
| `riders.csv` | 4,094 | 240 | `rider_id` | 60 riders per city |
| `experiment_assignment.csv` | 1,260,629 | 42,000 | `customer_id` | 1-to-1 with `customers.csv`, assigned `2026-09-28` |
| `cost_rider_by_hour.csv` | 208 | 24 | `hour` | Hourly rider payout per order (`0`–`23`) |
| `cost_sheet.json` | 324 | — | — | Margin, packaging, and night store fixed-cost constants |

---

## 2. Table & Column Specifications

### 2.1 `orders.csv` (340,249 raw rows; 336,547 unique `order_id`s)

| Column | Raw Type | Target Type | Nulls (Raw) | Valid Values / Observed Rules |
|---|---|---|---:|---|
| `order_id` | string | `VARCHAR(32)` | 0 | `O#######` (customer order), `T#######` (QA test order), `O#######-R` (refund adjustment). `3,702` duplicate rows (`1,133` exact, `2,569` raw-conflicting across source/city/timestamp representation; `0` business conflicts after IST + city normalization). |
| `customer_id` | string | `VARCHAR(32)` | 0 | FK to `customers.customer_id` for all non-test rows (`0` orphans); `C_TEST_QA` for all `917` test rows. |
| `store_id` | string | `VARCHAR(16)` | 0 | FK to `stores.store_id` (`0` orphans across all rows). |
| `rider_id` | string | `VARCHAR(16)` | 0 | FK to `riders.rider_id` (`0` orphans across all rows). |
| `city` | string | `VARCHAR(32)` | 0 | 13 raw variants mapped to 4 canonical cities: `Bengaluru` (`Bengaluru`, `bengaluru `, `Bangalore`, `BLR`), `Mumbai` (`Mumbai`, `Bombay`, `mumbai`), `Gurugram` (`Gurugram`, `Gurgaon`, `gurugram`), `Hyderabad` (`Hyderabad`, `hyderabad `, `Hyd`). |
| `created_at` | string | `TIMESTAMP` (IST) | 0 | `app` (`238,025` rows): naive IST `YYYY-MM-DD HH:MM:SS`. `legacy_pos` (`102,224` rows): UTC ISO-8601 `YYYY-MM-DDTHH:MM:SSZ` (`10,423` shift calendar date upon UTC->IST conversion). |
| `source_system` | string | `VARCHAR(16)` | 0 | `app` (`238,025`) or `legacy_pos` (`102,224`). |
| `status` | string | `VARCHAR(16)` | 0 | `DELIVERED` (`321,328` raw / `316,981` clean non-test), `REFUNDED` (`10,128` raw / `10,005` unique), `CANCELLED` (`8,793` raw / `8,661` clean non-test). |
| `gmv` | double | `NUMERIC(12,2)` | 0 | Gross Merchandise Value in INR. Range `[1.00, 4088.40]` for non-refunds; `[-3166.67, -24.55]` (negative) for `REFUNDED`. |
| `discount` | double | `NUMERIC(12,2)` | 0 | Promotional discount in INR (`[0.00, 75.00]`). Never exceeds `gmv` on clean delivered orders. |
| `delivery_fee` | double | `NUMERIC(12,2)` | 0 | Customer delivery fee in INR: `15.00` (day delivered), `25.00` (night control), `0.00` (night `free_delivery` and `REFUNDED`). |
| `promo_code` | string | `VARCHAR(16)` | 280,899 | `SAVE15` (`53,726`), `NIGHT15` (`5,624`), or null. |
| `promised_minutes` | int | `INTEGER` | 0 | `10` for day orders (`06:00–23:59`), `15` for night orders (`00:00–03:59`). |
| `delivered_minutes` | double | `INTEGER` | 18,921 | Actual delivery duration (`4` to `27` min). Null only for `CANCELLED` (`8,793`) and `REFUNDED` (`10,128`); `0` nulls on `DELIVERED`. |
| `is_test` | boolean | `BOOLEAN` | 0 | `True` (`917` raw / `900` unique `T*` orders by `C_TEST_QA`), `False` (`339,332` raw / `335,647` unique). |

### 2.2 `customers.csv` (42,000 rows)

| Column | Type | Nulls | Notes |
|---|---|---:|---|
| `customer_id` | `VARCHAR(32)` | 0 | Unique (`C000000`–`C041999`). |
| `city` | `VARCHAR(32)` | 0 | `Bengaluru` (14,374), `Mumbai` (12,641), `Gurugram` (7,527), `Hyderabad` (7,458). |
| `signup_date` | `DATE` | 0 | Range `2025-06-30` to `2026-08-03`. |

### 2.3 `stores.csv` (28 rows)

| Column | Type | Nulls | Notes |
|---|---|---:|---|
| `store_id` | `VARCHAR(16)` | 0 | Unique store code (`SBEN00`–`SBEN06`, etc.). |
| `city` | `VARCHAR(32)` | 0 | 7 stores per canonical city. |
| `night_enabled` | `BOOLEAN` | 0 | 16 stores `True` (4 per city), 12 stores `False` (3 per city). |

### 2.4 `riders.csv` (240 rows)

| Column | Type | Nulls | Notes |
|---|---|---:|---|
| `rider_id` | `VARCHAR(16)` | 0 | Unique rider code (`RBEN000`–`RHYD059`). |
| `city` | `VARCHAR(32)` | 0 | 60 riders per canonical city. |

### 2.5 `experiment_assignment.csv` (42,000 rows)

| Column | Type | Nulls | Notes |
|---|---|---:|---|
| `customer_id` | `VARCHAR(32)` | 0 | Exact 1-to-1 match with `customers.csv` (`0` missing in either direction). |
| `experiment_group` | `VARCHAR(32)` | 0 | `free_delivery` (`21,098`), `control` (`20,902`). |
| `assigned_at` | `DATE` | 0 | `2026-09-28` for all `42,000` rows. |

### 2.6 `cost_sheet.json` & `cost_rider_by_hour.csv`

- `gross_margin_on_goods`: `0.22` (22% of `GMV - discount`)
- `packaging_cost_per_order`: `7.0` INR
- `night_store_cost_per_store_per_night_inr`: `2300.0` INR per `night_enabled` store per night (`00:00–04:00` IST) since launch (`2026-09-28` through `2026-11-22`, 56 nights × 16 stores = 896 store-nights = ₹2,060,800)
- `rider_cost_per_order`:
  - Hours `0–3` (Night): `₹58.00`
  - Hours `4–5`, `22–23` (Shoulder): `₹42.00`
  - Hours `6–21` (Day core): `₹34.00`
