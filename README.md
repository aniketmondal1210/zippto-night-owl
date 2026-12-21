# Zippto Night Owl — are late-night orders making or losing money?

Data Analyst (Gen AI) Build project. Zippto launched midnight–4 AM delivery in 4 cities
8 weeks ago and waived the delivery fee for a random half of users. The CFO thinks nights
burn cash; Growth says they build a habit. This project settles it with data.

## Decision

**Keep nights, but shrink and reprice them.** Night orders lose **₹21.52 per order** after
night store costs (₹6.32 lakh over 8 weeks) vs day **+₹97.17/order**, so the CFO is right
about the current model. But Bengaluru is near breakeven (−₹1.77/order), repeat behaviour
is strong (85.7%), and night on-time performance beats daytime (80.3% vs 66.6%). The loss
is concentrated in Hyderabad (−₹52.14/order) and Gurugram (−₹50.65) store footprint and in
blanket free delivery. End free delivery, consolidate/pause Hyderabad & Gurugram night
stores, and re-test Bengaluru + Mumbai against breakeven thresholds (~47 orders/store-night).

## Key findings

- 316,981 delivered orders after cleaning (16 weeks); 29,343 night orders since launch
  (16.89% of orders). Night AOV ₹475.08 vs day ₹575.30.
- Night orders earn +₹48.71/order **before** store cost; keeping 16 stores open costs
  ₹70.23/order at current volume (32.7 orders/store-night vs breakeven 47.2).
- Free delivery: +14.85% night orders/assigned user (0.7467 vs 0.6501), but conversion
  flat (+0.35pp, p=0.38), AOV unchanged, lift decays +36.6% (week 1) → ~0% (week 8), and
  contribution per assigned user **falls** ₹12.48 (p<0.001).
- No daytime halo: night users' day orders (3.439) match non-night users' (3.437).
- Forecast: ~3,500 night orders/week for the next 4 weeks if nothing changes.

## Deliverables in this repo

| Requirement | Where |
|---|---|
| M1 Data quality | Report §M1; `analysis.py` (`load_and_clean`) |
| M2 Unit economics by hour band & city | Report §M2; `outputs/hour_band_economics.csv`, `outputs/city_night_economics.csv` |
| M3 The 12 questions with queries | [`ANSWER_TABLE.md`](ANSWER_TABLE.md); runnable SQL in [`sql/answers.sql`](sql/answers.sql) |
| M4 Experiment readout | Report §M4; `outputs/experiment_weekly.csv` |
| M5 Dashboard (city / hour band / week / experiment group filters, drill-down) | [`dashboard/index.html`](dashboard/index.html) — self-contained, open in any browser; also includes bonus ask-the-data |
| M6 CFO memo (1 page) | [`report/CFO_Memo.pdf`](report/CFO_Memo.pdf) |
| M7 AI judgment | Report §M7 (summary below) |
| Full report | [`report/Zippto_Night_Owl_Report.pdf`](report/Zippto_Night_Owl_Report.pdf) |
| Notebook | [`notebooks/zippto_night_owl.ipynb`](notebooks/zippto_night_owl.ipynb) |
| Bonus | Daytime halo test + 4-week forecast (report); ask-the-data (dashboard) |

## How to run
```

bash
pip install -r requirements.txt
# place the dataset files in data/raw/ (orders.csv, customers.csv, stores.csv,
# riders.csv, experiment_assignment.csv, cost_sheet.json, cost_rider_by_hour.csv)
python analysis.py        # cleaning, 12 answers, experiment, outputs/*.csv + metrics.json
python make_charts.py     # charts/*.png
python make_dashboard.py  # dashboard/index.html
python make_report.py     # report/*.pdf (needs reportlab + DejaVu fonts for ₹)

```
SQL: load the CSVs into DuckDB (load `orders.created_at` as VARCHAR — see the warning at
the top of `sql/answers.sql`) and run the file; it reproduces all 12 answers exactly.
The pandas and SQL pipelines were cross-checked against each other.

## Cleaning decisions that matter

1. **Dedupe by `order_id`, not exact rows** — exact-duplicate removal finds only 1,133 of
   3,702 duplicate rows; the rest differ only in city spelling and/or UTC-vs-IST
   representation of the same instant.
2. **Timestamps**: `app` = naive IST, `legacy_pos` = UTC (102,224 rows) → converted to IST.
3. **City**: trim whitespace first (`'bengaluru '` has a trailing space), then map
   Bombay/Bangalore/BLR/Gurgaon/Hyd/lower-case variants: 13 spellings → 4 cities.
4. **Refunds** are negative rows (`order_id` + `-R`) timestamped 6 hours after the order;
   they are linked back to the original order for city/night/week attribution.
5. **Test orders** (`is_test`, 917 raw rows) removed after dedupe.
6. **Night store cost** charged for all 16 stores × 56 nights (₹20,60,800), including any
   store-night with no orders (in this data, none — minimum 10 orders).

## AI judgment (M7 summary)

AI helped write the pipeline, SQL, charts, dashboard and report draft, and profiled the
raw data. Every headline number was computed twice (pandas + DuckDB SQL) and cleaning was
validated by invariants (cleaned city = store/customer city; all refunds link; row counts
reconcile). AI was wrong twice, both caught by checks: exact-duplicate detection missed
2,569 duplicates, and the first city map silently left `'bengaluru '`/`'hyderabad '`
(trailing space) unmapped, creating phantom cities. Full detail in the report.

## Submission checklist

- [ ] Create a **public** GitHub repo (after the brief unlocks) and push this folder.
- [ ] Report link: `report/Zippto_Night_Owl_Report.pdf` in the repo (public), or upload
      it and paste the public link in the submission form.
- [ ] Dashboard link: enable GitHub Pages for this repo and link
      `https://<username>.github.io/<repo>/dashboard/` — or host `dashboard/index.html`
      on any static host. It needs no server or build step.
- [ ] Walkthrough prep: be ready to explain (1) a cleaning decision (dedupe by order_id /
      trailing-space cities / refund linkage), (2) margin build-up (net revenue → rider →
      packaging → night store cost; breakeven 47.2 orders/store-night), and (3) why the
      experiment result could be wrong (novelty decay, conditioning on ordering,
      spillovers) — all covered in the report.
```

`