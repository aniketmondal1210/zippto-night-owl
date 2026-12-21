#!/usr/bin/env python3
"""
Zippto Night Owl — reproducible analysis.

Definitions (from questions.md):
  Night       = placed 00:00-04:00 IST. Everything else is day.
  Since launch= placed on/after 28 Sep 2026 00:00 IST (8 weeks to 22 Nov 2026).
  Cleaned     = deduplicated by order_id, test orders removed, city spellings
                canonicalised, timestamps converted to IST, delivered orders
                for order metrics. Refunds are negative rows (order_id + '-R')
                linked back to the original delivered order, so a refund is
                attributed to the original order's city / night-day / week,
                not to the refund row's own timestamp (which is +6 hours).

Margin (cost_sheet.json):
  Net revenue = 22% * (GMV - discount) + delivery fee
  Contribution = net revenue - rider cost (by IST hour) - Rs7 packaging
                 - night store cost (night orders only).
  Night store cost = Rs2,300 per night-enabled store per night since launch
  (16 stores x 56 nights), including any store-night with no orders.
  A refund-adjusted sensitivity is reported separately; the headline answer
  to Q6 follows the literal definition in the brief, which does not list
  refunds in the margin build-up.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "data" / "raw"
OUT = ROOT / "outputs"
OUT.mkdir(exist_ok=True)

LAUNCH = pd.Timestamp("2026-09-28")
CITY_MAP = {
    "bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru",
    "mumbai": "Mumbai", "bombay": "Mumbai",
    "gurugram": "Gurugram", "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad", "hyd": "Hyderabad",
}


def load_and_clean():
    orders = pd.read_csv(RAW / "orders.csv")
    customers = pd.read_csv(RAW / "customers.csv", parse_dates=["signup_date"])
    stores = pd.read_csv(RAW / "stores.csv")
    riders = pd.read_csv(RAW / "riders.csv")
    experiment = pd.read_csv(RAW / "experiment_assignment.csv")
    rider_cost = pd.read_csv(RAW / "cost_rider_by_hour.csv")
    cost_sheet = json.loads((RAW / "cost_sheet.json").read_text())

    raw = orders.copy()
    # --- timestamps to IST: app = naive IST, legacy_pos = UTC ('Z') ---
    ist = pd.Series(index=orders.index, dtype="datetime64[ns]")
    app = orders["source_system"] == "app"
    ist.loc[app] = pd.to_datetime(orders.loc[app, "created_at"])
    ist.loc[~app] = (
        pd.to_datetime(orders.loc[~app, "created_at"], utc=True)
        .dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
    )
    orders["placed_at_ist"] = ist
    # --- city: strip whitespace (e.g. 'bengaluru ') then canonicalise ---
    orders["city_clean"] = (
        orders["city"].str.strip().str.lower().map(CITY_MAP)
    )
    assert orders["city_clean"].notna().all()

    quality = {}
    quality["raw_rows"] = len(raw)
    quality["utc_rows"] = int(raw["created_at"].str.endswith("Z").sum())
    quality["legacy_pos_rows"] = int((raw["source_system"] == "legacy_pos").sum())
    quality["duplicate_extra_rows"] = int(len(raw) - raw["order_id"].nunique())
    quality["duplicate_groups"] = int(raw.loc[raw.duplicated("order_id", keep=False), "order_id"].nunique())
    quality["exact_duplicate_extra_rows"] = int(raw.duplicated().sum())
    quality["noncanonical_city_rows"] = int(
        (~raw["city"].isin(["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"])).sum()
    )
    quality["whitespace_city_rows"] = int((raw["city"] != raw["city"].str.strip()).sum())
    quality["city_variants_raw"] = int(raw["city"].nunique())
    quality["test_rows_raw"] = int(raw["is_test"].sum())
    quality["status_raw"] = raw["status"].value_counts().to_dict()

    # Dedupe by order_id first (duplicates may differ only in city spelling
    # and/or timestamp representation of the same instant), then drop tests.
    clean = orders.drop_duplicates("order_id", keep="first").copy()
    quality["rows_after_dedupe"] = len(clean)
    quality["test_rows_after_dedupe"] = int(clean["is_test"].sum())
    clean = clean[~clean["is_test"]].copy()
    quality["rows_after_test_removal"] = len(clean)
    quality["status_clean"] = clean["status"].value_counts().to_dict()
    quality["missing_delivered_minutes_raw"] = int(raw["delivered_minutes"].isna().sum())

    delivered = clean[clean["status"] == "DELIVERED"].copy()
    refunds = clean[clean["status"] == "REFUNDED"].copy()
    cancelled = clean[clean["status"] == "CANCELLED"].copy()
    refunds["base_order_id"] = refunds["order_id"].str.removesuffix("-R")
    refunds["refund_amount"] = -refunds["gmv"]
    quality["refund_rows_clean"] = len(refunds)
    quality["refund_amount_total"] = float(refunds["refund_amount"].sum())
    quality["refunds_linked_to_delivered"] = int(
        refunds["base_order_id"].isin(delivered["order_id"]).sum()
    )

    refund_by_order = refunds.groupby("base_order_id")["refund_amount"].sum()
    delivered["refund_amount"] = delivered["order_id"].map(refund_by_order).fillna(0.0)
    delivered["net_gmv"] = delivered["gmv"] - delivered["refund_amount"]
    delivered["hour"] = delivered["placed_at_ist"].dt.hour
    delivered["is_night"] = delivered["hour"] < 4
    delivered["since_launch"] = delivered["placed_at_ist"] >= LAUNCH
    delivered["week_start"] = (
        delivered["placed_at_ist"].dt.normalize()
        - pd.to_timedelta(delivered["placed_at_ist"].dt.weekday, unit="d")
    )
    delivered["week_no_since_launch"] = (
        (delivered["placed_at_ist"] - LAUNCH).dt.days // 7 + 1
    )
    delivered["on_time"] = delivered["delivered_minutes"] <= delivered["promised_minutes"]

    def hour_band(h):
        if h < 4: return "00-04 Night"
        if h < 10: return "06-10 Morning"
        if h < 14: return "10-14 Midday"
        if h < 18: return "14-18 Afternoon"
        if h < 22: return "18-22 Evening"
        return "22-24 Late evening"
    delivered["hour_band"] = delivered["hour"].map(hour_band)

    # --- unit economics ---
    rider_map = dict(zip(rider_cost["hour"], rider_cost["rider_cost_per_order"]))
    delivered["rider_cost"] = delivered["hour"].map(rider_map)
    delivered["net_revenue"] = (
        cost_sheet["gross_margin_on_goods"] * (delivered["gmv"] - delivered["discount"])
        + delivered["delivery_fee"]
    )
    delivered["contribution_pre_store"] = (
        delivered["net_revenue"] - delivered["rider_cost"]
        - cost_sheet["packaging_cost_per_order"]
    )
    # refund-adjusted sensitivity (goods margin on net-of-refund GMV)
    delivered["contribution_pre_store_refund_adj"] = (
        cost_sheet["gross_margin_on_goods"]
        * (delivered["gmv"] - delivered["refund_amount"] - delivered["discount"])
        + delivered["delivery_fee"] - delivered["rider_cost"]
        - cost_sheet["packaging_cost_per_order"]
    )

    delivered = delivered.merge(
        experiment[["customer_id", "experiment_group"]], on="customer_id", how="left"
    )
    return {
        "raw": raw, "clean": clean, "delivered": delivered, "refunds": refunds,
        "cancelled": cancelled, "customers": customers, "stores": stores,
        "riders": riders, "experiment": experiment, "cost_sheet": cost_sheet,
        "quality": quality,
    }


def night_store_cost(stores, cost_sheet, since):
    """Total night store cost since launch, incl. store-nights with no orders."""
    night_stores = stores[stores["night_enabled"]]
    nights = pd.date_range(LAUNCH, since["placed_at_ist"].max().normalize(), freq="D")
    # 28 Sep .. 22 Nov inclusive = 56 nights (the 8 weeks since launch)
    total = len(night_stores) * len(nights) * cost_sheet["night_store_cost_per_store_per_night_inr"]
    # verify coverage: store-nights that actually had orders
    night_orders = since[since["is_night"]]
    covered = night_orders.groupby(
        ["store_id", night_orders["placed_at_ist"].dt.normalize()]
    ).ngroups
    return {
        "night_enabled_stores": int(len(night_stores)),
        "nights": int(len(nights)),
        "store_nights_total": int(len(night_stores) * len(nights)),
        "store_nights_with_orders": int(covered),
        "store_nights_with_no_orders": int(len(night_stores) * len(nights) - covered),
        "cost_per_store_night": cost_sheet["night_store_cost_per_store_per_night_inr"],
        "total_cost": float(total),
        "per_city_total_cost": float(
            total / night_stores["city"].nunique()
        ),  # 4 night stores in each city
    }


def mean_diff(a, b):
    """Difference in means (a-b) with normal-approx 95% CI and p-value."""
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    diff = a.mean() - b.mean()
    se = np.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
    return {
        "a_mean": float(a.mean()), "b_mean": float(b.mean()),
        "diff": float(diff), "se": float(se),
        "ci_low": float(diff - 1.96 * se), "ci_high": float(diff + 1.96 * se),
        "p_value": float(2 * stats.norm.sf(abs(diff / se))) if se else None,
    }


def main():
    d = load_and_clean()
    delivered, since = d["delivered"], d["delivered"][d["delivered"]["since_launch"]].copy()
    q = d["quality"]
    nsc = night_store_cost(d["stores"], d["cost_sheet"], since)
    night, day = since[since["is_night"]], since[~since["is_night"]]

    def contribution(frame, store_cost):
        total = frame["contribution_pre_store"].sum() - store_cost
        return {"orders": int(len(frame)), "total": float(total),
                "per_order": float(total / len(frame)),
                "pre_store_per_order": float(frame["contribution_pre_store"].mean()),
                "net_revenue_per_order": float(frame["net_revenue"].mean()),
                "rider_per_order": float(frame["rider_cost"].mean()),
                "store_cost_per_order": float(store_cost / len(frame)) if len(frame) else 0.0}

    margin_night = contribution(night, nsc["total_cost"])
    margin_day = contribution(day, 0.0)
    margin_night_refund_adj = float(
        (night["contribution_pre_store_refund_adj"].sum() - nsc["total_cost"]) / len(night)
    )
    margin_day_refund_adj = float(day["contribution_pre_store_refund_adj"].mean())

    city_net = (
        since.groupby("city_clean")
        .agg(orders=("order_id", "size"), gmv=("gmv", "sum"),
             refunds=("refund_amount", "sum"), net_gmv=("net_gmv", "sum"))
        .sort_values("net_gmv", ascending=False)
    )
    city_night_margin = {}
    for city, grp in night.groupby("city_clean"):
        c = contribution(grp, nsc["per_city_total_cost"])
        c.update({"aov": float(grp["gmv"].mean()),
                  "orders_per_store_night": float(len(grp) / (4 * nsc["nights"])),
                  "breakeven_orders_per_store_night": float(
                      nsc["cost_per_store_night"] / grp["contribution_pre_store"].mean()),
                  "on_time_pct": float(grp["on_time"].mean() * 100),
                  "refund_rate_pct": float(grp["refund_amount"].sum() / grp["gmv"].sum() * 100)})
        city_night_margin[city] = c

    night_customers = night.groupby("customer_id").size()
    assigned = d["experiment"].groupby("experiment_group").size()
    exp_night_orders = night.groupby("experiment_group").size()
    per_user = {g: float(exp_night_orders[g] / assigned[g]) for g in assigned.index}
    lift = per_user["free_delivery"] / per_user["control"] - 1

    answers = {
        "q1_delivered_orders_clean_all_weeks": int(len(delivered)),
        "q2_net_gmv_by_city_since_launch": {
            city: {"orders": int(r.orders), "gmv": float(r.gmv),
                   "refunds": float(r.refunds), "net_gmv": float(r.net_gmv)}
            for city, r in city_net.iterrows()
        },
        "q3_night_share_pct_since_launch": float(since["is_night"].mean() * 100),
        "q3_night_orders": int(len(night)), "q3_total_orders_since_launch": int(len(since)),
        "q4_aov_night": float(night["gmv"].mean()), "q4_aov_day": float(day["gmv"].mean()),
        "q5_on_time_pct_night": float(night["on_time"].mean() * 100),
        "q5_on_time_pct_day": float(day["on_time"].mean() * 100),
        "q6_contribution_per_order_night": margin_night["per_order"],
        "q6_contribution_per_order_day": margin_day["per_order"],
        "q6_detail": {"night": margin_night, "day": margin_day,
                      "night_refund_adjusted_per_order": margin_night_refund_adj,
                      "day_refund_adjusted_per_order": margin_day_refund_adj,
                      "night_store_cost": nsc},
        "q7_most_negative_city": min(city_night_margin, key=lambda c: city_night_margin[c]["per_order"]),
        "q7_city_night_margin": city_night_margin,
        "q8_night_repeat_rate_pct": float((night_customers >= 2).mean() * 100),
        "q8_night_customers": int(len(night_customers)),
        "q8_repeat_customers": int((night_customers >= 2).sum()),
        "q9_refund_rate_pct_night": float(night["refund_amount"].sum() / night["gmv"].sum() * 100),
        "q9_refund_rate_pct_day": float(day["refund_amount"].sum() / day["gmv"].sum() * 100),
        "q10_duplicate_rows_removed": q["duplicate_extra_rows"],
        "q11_raw_rows_utc": q["utc_rows"],
        "q12_night_orders_per_assigned_user": per_user,
        "q12_assigned_users": {g: int(assigned[g]) for g in assigned.index},
        "q12_night_orders_by_group": {g: int(exp_night_orders[g]) for g in assigned.index},
        "q12_lift_pct": float(lift * 100),
    }

    # ---------- experiment readout (per assigned user = intention-to-treat) ----------
    users = d["experiment"].copy()
    night_by_user = night.groupby("customer_id").agg(
        night_orders=("order_id", "size"), night_gmv=("gmv", "sum"),
        night_pre_store=("contribution_pre_store", "sum"))
    day_by_user = day.groupby("customer_id").agg(
        day_orders=("order_id", "size"), day_gmv=("gmv", "sum"),
        day_pre_store=("contribution_pre_store", "sum"))
    pre = delivered[~delivered["since_launch"]]
    pre_by_user = pre.groupby("customer_id").agg(
        pre_orders=("order_id", "size"), pre_gmv=("gmv", "sum"))
    users = (users.join(night_by_user, on="customer_id")
             .join(day_by_user, on="customer_id")
             .join(pre_by_user, on="customer_id")
             .fillna(0))
    users = users.merge(d["customers"], on="customer_id", how="left")
    free = users[users["experiment_group"] == "free_delivery"]
    ctrl = users[users["experiment_group"] == "control"]
    experiment_readout = {
        "conversion_pct": {
            "free_delivery": float((free["night_orders"] > 0).mean() * 100),
            "control": float((ctrl["night_orders"] > 0).mean() * 100),
            **{k: v * 100 for k, v in mean_diff(free["night_orders"] > 0, ctrl["night_orders"] > 0).items()
               if k in ("diff", "ci_low", "ci_high")},
            "p_value": mean_diff(free["night_orders"] > 0, ctrl["night_orders"] > 0)["p_value"],
        },
        "night_orders_per_user": mean_diff(free["night_orders"], ctrl["night_orders"]),
        "night_gmv_per_user": mean_diff(free["night_gmv"], ctrl["night_gmv"]),
        "night_pre_store_contribution_per_user": mean_diff(free["night_pre_store"], ctrl["night_pre_store"]),
        "day_orders_per_user_since_launch": mean_diff(free["day_orders"], ctrl["day_orders"]),
        "day_pre_store_contribution_per_user": mean_diff(free["day_pre_store"], ctrl["day_pre_store"]),
        "pre_period_orders_per_user_balance": mean_diff(free["pre_orders"], ctrl["pre_orders"]),
        "pre_period_gmv_per_user_balance": mean_diff(free["pre_gmv"], ctrl["pre_gmv"]),
        "city_mix_pct": pd.crosstab(users["experiment_group"], users["city"],
                                    normalize="index").mul(100).round(2).to_dict("index"),
        "aov_night_by_group": night.groupby("experiment_group")["gmv"].mean().to_dict(),
        "orders_per_night_user_by_group": {
            g: float(len(night[night["experiment_group"] == g])
                     / night[night["experiment_group"] == g]["customer_id"].nunique())
            for g in assigned.index
        },
    }
    weekly_exp = (
        night.groupby(["week_no_since_launch", "experiment_group"]).size().unstack(fill_value=0)
    )
    weekly_exp["free_per_user"] = weekly_exp["free_delivery"] / assigned["free_delivery"]
    weekly_exp["control_per_user"] = weekly_exp["control"] / assigned["control"]
    weekly_exp["lift_pct"] = (weekly_exp["free_per_user"] / weekly_exp["control_per_user"] - 1) * 100
    experiment_readout["weekly_lift"] = weekly_exp.reset_index().to_dict("records")
    # novelty trend: lift regressed on week
    slope, intercept, r, p, se = stats.linregress(
        weekly_exp.index.astype(float), weekly_exp["lift_pct"])
    experiment_readout["novelty_trend"] = {
        "lift_slope_pp_per_week": float(slope), "p_value": float(p), "r": float(r)}

    # ---------- halo / bonus ----------
    all_users = d["customers"].set_index("customer_id").join(
        night_by_user).join(day_by_user).join(pre_by_user).fillna(0)
    all_users["night_user"] = all_users["night_orders"] > 0
    halo = all_users.groupby("night_user").agg(
        users=("city", "size"), day_orders_since=("day_orders", "mean"),
        pre_orders=("pre_orders", "mean")).reset_index()
    halo["day_change"] = halo["day_orders_since"] - halo["pre_orders"]

    weekly_night = night.groupby("week_no_since_launch").size()
    # 4-week forecast: linear trend on weeks 5-8 (post-novelty) + residual interval
    recent = weekly_night.iloc[-4:]
    x = np.arange(1, 5)
    coef = np.polyfit(x, recent.values, 1)
    resid = recent.values - np.polyval(coef, x)
    resid_sd = float(np.std(resid, ddof=2)) if len(resid) > 2 else float(np.std(resid))
    forecast = []
    for i in range(1, 5):
        point = float(np.polyval(coef, 4 + i))
        forecast.append({"forecast_week": i, "night_orders_point": point,
                         "low_approx_95": point - 1.96 * resid_sd,
                         "high_approx_95": point + 1.96 * resid_sd})
    # day-of-week profile of night orders
    dow = night.groupby(night["placed_at_ist"].dt.day_name()).size()
    dow_order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    dow = dow.reindex(dow_order)

    metrics = {"quality": q, "answers": answers,
               "experiment": experiment_readout,
               "halo": halo.to_dict("records"),
               "forecast_4wk": forecast,
               "weekly_night_orders": {int(k): int(v) for k, v in weekly_night.items()},
               "night_orders_by_weekday": {k: int(v) for k, v in dow.items()}}
    (OUT / "metrics.json").write_text(json.dumps(metrics, indent=2, default=str))

    # ---------- summary tables for report / dashboard ----------
    band_order = ["00-04 Night", "06-10 Morning", "10-14 Midday",
                  "14-18 Afternoon", "18-22 Evening", "22-24 Late evening"]
    hour_band = since.groupby("hour_band").agg(
        orders=("order_id", "size"), aov=("gmv", "mean"),
        net_revenue_per_order=("net_revenue", "mean"),
        rider_per_order=("rider_cost", "mean"),
        contribution_pre_store_per_order=("contribution_pre_store", "mean"),
        on_time_pct=("on_time", lambda s: s.mean() * 100),
        refund_rate_pct=("refund_amount", "sum"))
    hour_band["refund_rate_pct"] = (
        since.groupby("hour_band")["refund_amount"].sum()
        / since.groupby("hour_band")["gmv"].sum() * 100)
    hour_band = hour_band.reindex(band_order)
    # allocate night store cost to the night band only
    hour_band["store_cost_per_order"] = 0.0
    hour_band.loc["00-04 Night", "store_cost_per_order"] = nsc["total_cost"] / len(night)
    hour_band["contribution_per_order"] = (
        hour_band["contribution_pre_store_per_order"] - hour_band["store_cost_per_order"])
    hour_band.to_csv(OUT / "hour_band_economics.csv")

    city_night = pd.DataFrame(city_night_margin).T
    city_night.to_csv(OUT / "city_night_economics.csv")
    city_net.to_csv(OUT / "city_net_gmv.csv")
    weekly_exp.to_csv(OUT / "experiment_weekly.csv")

    weekly = since.groupby(["week_start", "is_night"]).agg(
        orders=("order_id", "size"), gmv=("gmv", "sum"), aov=("gmv", "mean"),
        on_time_pct=("on_time", lambda s: s.mean() * 100)).reset_index()
    weekly.to_csv(OUT / "weekly_orders.csv", index=False)

    store_night = night.groupby(["city_clean", "store_id"]).agg(
        orders=("order_id", "size"), aov=("gmv", "mean"),
        pre_store_per_order=("contribution_pre_store", "mean")).reset_index()
    store_night["orders_per_night"] = store_night["orders"] / nsc["nights"]
    store_night["contribution_per_order"] = (
        store_night["pre_store_per_order"]
        - nsc["nights"] * nsc["cost_per_store_night"] / store_night["orders"])
    store_night.sort_values("contribution_per_order").to_csv(
        OUT / "store_night_economics.csv", index=False)

    # dashboard aggregate: city x hour_band x week x experiment group
    dash = since.copy()
    dash["week_label"] = dash["week_start"].dt.strftime("%Y-%m-%d")
    agg = dash.groupby(["city_clean", "hour_band", "week_label", "experiment_group"]).agg(
        orders=("order_id", "size"), gmv=("gmv", "sum"), refunds=("refund_amount", "sum"),
        net_revenue=("net_revenue", "sum"), rider_cost=("rider_cost", "sum"),
        pre_store=("contribution_pre_store", "sum"),
        on_time_orders=("on_time", "sum"),
        customers=("customer_id", "nunique")).reset_index()
    agg.to_csv(OUT / "dashboard_aggregate.csv", index=False)

    # cleaned delivered orders (for SQL / notebook verification), gzipped
    cols = ["order_id", "customer_id", "store_id", "city_clean", "placed_at_ist",
            "hour", "hour_band", "is_night", "since_launch", "week_start",
            "gmv", "discount", "delivery_fee", "promo_code", "refund_amount",
            "net_gmv", "promised_minutes", "delivered_minutes", "on_time",
            "rider_cost", "net_revenue", "contribution_pre_store", "experiment_group"]
    delivered[cols].to_csv(OUT / "cleaned_delivered_orders.csv.gz", index=False)

    print(json.dumps(answers, indent=2, default=str))
    print("\nExperiment:", json.dumps(experiment_readout, indent=2, default=str))
    return metrics


if __name__ == "__main__":
    main()
