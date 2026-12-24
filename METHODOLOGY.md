# Methodology and data dictionary

## Definitions
- Night order: placed 00:00–04:00 IST. Everything else is a day order.
- Since launch: orders on or after 28 September 2026, 00:00 IST.
- All answers use cleaned, delivered orders only.

## Files
- `data/raw/orders.csv` — orders with GMV, discount, delivery fee, promo code,
  promised/delivered minutes, status and test flag (not committed; see .gitignore).
- `data/raw/customers.csv`, `stores.csv`, `riders.csv` — reference tables.
- `data/raw/experiment_assignment.csv` — free-delivery vs control assignment.
- `data/raw/cost_sheet.json`, `cost_rider_by_hour.csv` — rider, packaging and
  night store costs.
- `outputs/` — the summary tables behind the report and dashboard.

## Cleaning (340,249 raw rows → 316,981 delivered orders)
1. Deduplicate by `order_id` (3,702 duplicates removed; exact-row matching
   finds only 1,133 because duplicates differ in city spelling or timestamp format).
2. Convert `legacy_pos` timestamps from UTC to IST (102,224 rows); `app` rows
   are already IST.
3. Trim whitespace, then map 13 city spellings to Bengaluru, Mumbai, Gurugram
   and Hyderabad (`'bengaluru '` with a trailing space alone affects 20,665 rows).
4. Link refund rows (`order_id + '-R'`, 6 hours after the order) back to the
   original order so refunds count against the right city, night and week.
5. Remove test orders.

## Contribution margin
Contribution per order = net revenue after discounts − rider cost − packaging
− night store cost. Night store cost is charged for every night-enabled store
on every night since launch (16 stores × 56 nights × ₹2,300 = ₹20,60,800),
including any store-night with no orders.

Night orders earn +₹48.71/order before store cost; store cost is ₹70.23/order
at current volume, giving −₹21.52/order. Breakeven is about 47 orders per
store-night versus 32.7 actual.

## Verification
Every one of the 12 answers was computed independently in Python (pandas) and
in DuckDB SQL (`sql/answers.sql`) against the raw CSVs; both agree exactly.
Load `orders.created_at` as VARCHAR in DuckDB so mixed UTC/IST values are not
corrupted by timestamp inference.
