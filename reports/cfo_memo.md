# MEMORANDUM

**TO:** Chief Financial Officer & Executive Leadership, Ziptto  
**FROM:** Analytics Engineering & Business Intelligence Team (Project NIGHT OWL)  
**DATE:** December 24, 2026  
**SUBJECT:** Economic Sustainability Assessment & Turnaround Plan for Night Operations (00:00–04:00 IST)

---

## Executive Verdict

**Is night delivery financially sustainable today?**  
**Not under its current store footprint and pricing structure — but the core unit economics ARE fundamentally viable and fixable.**

Across the 8 weeks since launch (`2026-09-28` to `2026-11-22`, `29,343` delivered night orders), Night Operations generated **`-₹631,513` in total contribution** (**`-₹21.52/order`**, or `-₹24.36/order` after refund margin leakage), compared with **`+₹14,030,314`** (**`+₹97.17/order`**) during Day hours.

However, the CFO's concern ("night burns cash") and Growth's thesis ("night builds sticky habits") are **both supported by the data**:
- **Night orders are already variable-margin positive (`+₹48.71/order`)** after paying the higher `₹58` night rider payout and `₹7` packaging.
- **Customer habit retention is exceptional:** **`85.72%`** of night-active customers (`7,687 / 8,968`) placed 2+ night orders in 8 weeks, and no statistically significant day-order cannibalization was detected (`+0.0326` day orders/user, `p = 0.275`, 95% CI `[-0.0260, +0.0912]`, 80%-power MDE `±0.0838` orders/user; while non-significance does not prove zero effect, the CI rules out material negative spillover beyond `-0.026` orders/user).
- **Two reversible management choices — not structural unit infeasibility — caused the entire `-₹631,513` deficit.**

---

## Where Money Is Being Lost (Root-Cause Breakdown)

1. **Tier-2 Dark-Store Overcapacity (`83.8%` of Night Loss):**
   Every night-enabled store incurs `₹2,300/night` (`₹128,800` per store over 56 nights; `₹2,060,800` across all 16 night stores). At `+₹48.71` variable contribution/order, break-even requires **47.2 orders/store-night**:
   - **Bengaluru:** `44.96` orders/store-night -> `-₹1.77/order` (`-₹17,816` total; store `SBEN01` is already profitable at `+₹637`).
   - **Mumbai:** `40.06` orders/store-night -> `-₹9.41/order` (`-₹84,422` total).
   - **Gurugram:** `23.39` orders/store-night -> `-₹50.65/order` (`-₹265,380` total).
   - **Hyderabad:** `22.59` orders/store-night -> **`-₹52.14/order`** (`-₹263,896` total — worst unit contribution).

2. **The Unconditional Free-Delivery Experiment Destroyed `₹255,349` in Margin:**
   While `free_delivery` lifted night orders per assigned user by **`+14.86%`** (`0.7467` vs `0.6501`, `p = 1.66e-10`), waiving the `₹25` fee slashed variable contribution from **`+₹61.99/order` (`control`)** to **`+₹37.26/order` (`free_delivery`)**, lowering variable contribution per assigned user from `₹40.30` to `₹27.82` (`-31%`). Moreover, `3,545` free-delivery orders (and `33.3%` of orders stacking `free_delivery + NIGHT15`) generated **negative variable contribution** on every delivery.

3. **Thin Late-Night Hours (`02:00–03:59` IST) & Elevated Refunds (`2.72%` vs `1.81%`):**
   - `00:00–01:59` drives `71.9%` of night demand (`21,077` orders), whereas `03:00–03:59` captures only `10.1%` (`2,963` orders, `3.3` orders/store-hour).
   - Night refund exposure (`2.72%` of GMV, `₹378,998`) is `50%` higher than Day (`1.81%`), unrelated to late deliveries (`4.40%` late vs `4.68%` on-time).

---

## Biggest Financial Risks

1. **Continuing blanket `₹0` delivery fees:** Permanently depresses variable contribution below fixed-cost coverage even in mature Bengaluru and Mumbai stores.
2. **Keeping 8 half-empty night stores open in Hyderabad and Gurugram:** Locks in `₹1,030,400` in fixed costs per 8 weeks while weekly night volume has plateaued around `~3,550–3,640` orders/week since Week 12.
3. **Sub-₹296 basket orders without delivery fees:** Lose cash on every marginal order (`3,992` variable-negative orders observed).

---

## Recommended Management Action Plan (Next 30 Days)

1. **End Unconditional Free Delivery; Reinstate `₹25` Base Fee (or Free Delivery Only at `MOV ≥ ₹499`):**
   - *Basis:* At `control`'s `+₹61.99/order` variable contribution, store break-even falls from `47.2` to **`37.1` orders/store-night** — moving **both Bengaluru and Mumbai into profitability** immediately if order density holds above 37/night. Ban `NIGHT15` + free-delivery stacking immediately.
2. **Consolidate Hyderabad & Gurugram from 4 Night Stores Each to 2 Central Night Hubs:**
   - *Basis:* Eliminates 4 under-utilized night stores (`4 × 56 × ₹2,300 = ₹515,200` fixed savings per 8 weeks), reducing break-even volume across those cities by 50%. Pilot for 2 weeks while tracking 15-min SLA (`80.3%` baseline) and catchment retention.
3. **Enforce `₹300` Minimum Basket Value for Promos / Small-Basket Surcharge Under `₹250`:**
   - *Basis:* Eliminates variable-negative orders where `22% × (GMV − Discount) + Fee < ₹65`.
4. **Pilot `02:00` IST Cutoff in Tier-2 Hubs & Audit Night SKU/Packing Refunds:**
   - *Basis:* Aligns operating shifts with the `00:00–01:59` demand peak (`71.9%` of night volume) and addresses the `50%` higher night refund rate (`2.72%`).

**Bottom Line:** Do **not** shut down Night Operations. Expand/preserve Night Operations in **Bengaluru and Mumbai** under `₹25`/MOV pricing, consolidate **Hyderabad and Gurugram** into lean 2-hub footprints, and use the **NIGHT OWL Scenario Simulator** to test price/hub tradeoffs before execution.
