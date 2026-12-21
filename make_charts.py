#!/usr/bin/env python3
"""Charts for the Zippto Night Owl report (reads outputs/metrics.json)."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parent
CH = ROOT / "charts"; CH.mkdir(exist_ok=True)
M = json.loads((ROOT / "outputs" / "metrics.json").read_text())
A, E = M["answers"], M["experiment"]

NAVY, TEAL, AMBER, RED, GREY = "#1b2a4a", "#0e7c7b", "#e8a33d", "#c0392b", "#8a94a6"
plt.rcParams.update({"font.size": 10, "axes.edgecolor": GREY, "axes.labelcolor": NAVY,
                     "text.color": NAVY, "xtick.color": NAVY, "ytick.color": NAVY,
                     "figure.facecolor": "white", "axes.facecolor": "white"})


def save(fig, name):
    fig.tight_layout(); fig.savefig(CH / name, dpi=200, bbox_inches="tight"); plt.close(fig)


# 1. Night margin waterfall vs day
n, d = A["q6_detail"]["night"], A["q6_detail"]["day"]
fig, ax = plt.subplots(figsize=(7.2, 3.6))
labels = ["Net revenue", "Rider", "Packaging", "Night store", "Night\ncontribution", "Day\ncontribution"]
vals = [n["net_revenue_per_order"], -n["rider_per_order"], -7, -n["store_cost_per_order"],
        n["per_order"], d["per_order"]]
cum = [vals[0], vals[0] + vals[1], vals[0] + vals[1] + vals[2], n["per_order"]]
colors = [TEAL, RED, RED, RED, RED, TEAL]
bottoms = [0, cum[1], cum[2], cum[3], 0, 0]
heights = [vals[0], -vals[1], -vals[2], -vals[3], vals[4], vals[5]]
# draw waterfall properly: bars from bottom to bottom+height
bottoms = [0, cum[1], cum[2], cum[3], min(0, vals[4]), 0]
heights = [vals[0], abs(vals[1]), abs(vals[2]), abs(vals[3]), abs(vals[4]), vals[5]]
for i, (b, h, c) in enumerate(zip(bottoms, heights, colors)):
    ax.bar(i, h, bottom=b, color=c, width=0.62)
    top = b + h
    label = f"Rs{vals[i]:,.2f}" if i not in (4, 5) else f"Rs{vals[i]:,.2f}"
    ax.text(i, top + 3, label, ha="center", fontsize=9, fontweight="bold")
ax.axhline(0, color=NAVY, lw=0.8)
ax.set_xticks(range(len(labels)), labels)
ax.set_ylabel("Rs per order")
ax.set_title("Night orders earn Rs48.71 before store cost; the store kills them", loc="left", fontweight="bold")
save(fig, "margin_waterfall.png")

# 2. City night margin + orders per store-night vs breakeven
city = A["q7_city_night_margin"]
order = sorted(city, key=lambda c: city[c]["per_order"])
fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.4), gridspec_kw={"width_ratios": [1.2, 1]})
axes[0].barh(order, [city[c]["per_order"] for c in order], color=[RED, RED, AMBER, TEAL])
for i, c in enumerate(order):
    axes[0].text(-1, i, f"Rs{city[c]['per_order']:,.2f}",
                 ha="right", va="center", fontsize=9, fontweight="bold", color="white")
axes[0].axvline(0, color=NAVY, lw=0.8)
axes[0].set_xlabel("Contribution per night order (Rs)")
axes[0].set_title("By city", loc="left", fontweight="bold")
y = range(len(order))
axes[1].barh([i + 0.2 for i in y], [city[c]["orders_per_store_night"] for c in order],
             height=0.38, color=TEAL, label="Actual")
axes[1].barh([i - 0.2 for i in y], [city[c]["breakeven_orders_per_store_night"] for c in order],
             height=0.38, color=GREY, label="Breakeven")
axes[1].set_yticks(list(y), order)
axes[1].set_xlabel("Orders per store-night")
axes[1].set_title("Volume vs breakeven", loc="left", fontweight="bold")
axes[1].legend(frameon=False, fontsize=8, loc="lower right", bbox_to_anchor=(1.0, -0.28), ncol=2)
save(fig, "city_margin.png")

# 3. Experiment weekly lift decay
wk = pd.DataFrame(E["weekly_lift"])
fig, ax = plt.subplots(figsize=(7.2, 3.4))
ax.bar(wk["week_no_since_launch"], wk["lift_pct"], color=AMBER)
ax.plot(wk["week_no_since_launch"], wk["lift_pct"], color=NAVY, marker="o", lw=1.5)
for _, r in wk.iterrows():
    ax.text(r["week_no_since_launch"], r["lift_pct"] + 0.8, f"{r['lift_pct']:.1f}%",
            ha="center", fontsize=8.5)
ax.axhline(0, color=NAVY, lw=0.8)
ax.set_xlabel("Week since launch"); ax.set_ylabel("Lift in night orders/user (%)")
ax.set_title("Free-delivery lift decays to zero by week 8 (novelty effect)", loc="left", fontweight="bold")
save(fig, "experiment_lift_decay.png")

# 4. Hour-band contribution
hb = pd.read_csv(ROOT / "outputs" / "hour_band_economics.csv", index_col=0)
fig, ax = plt.subplots(figsize=(7.2, 3.4))
colors = [RED if v < 0 else TEAL for v in hb["contribution_per_order"]]
ax.bar(hb.index, hb["contribution_per_order"], color=colors)
for i, v in enumerate(hb["contribution_per_order"]):
    ax.text(i, v + (2 if v >= 0 else -6), f"Rs{v:,.0f}", ha="center", fontsize=9, fontweight="bold")
ax.axhline(0, color=NAVY, lw=0.8)
ax.set_ylabel("Contribution per order (Rs)")
ax.set_title("Contribution per order by hour band, since launch", loc="left", fontweight="bold")
plt.setp(ax.get_xticklabels(), rotation=18, ha="right")
save(fig, "hour_band_margin.png")

# 5. Weekly night orders + 4-week forecast
weekly = M["weekly_night_orders"]
fc = M["forecast_4wk"]
fig, ax = plt.subplots(figsize=(7.2, 3.4))
weeks = sorted(int(k) for k in weekly)
ax.plot(weeks, [weekly[str(w)] if str(w) in weekly else weekly[w] for w in weeks],
        marker="o", color=NAVY, label="Actual night orders/week")
fx = [8 + f["forecast_week"] for f in fc]
ax.plot([8] + fx, [weekly[str(8)]] + [f["night_orders_point"] for f in fc],
        marker="o", color=AMBER, linestyle="--", label="Forecast (weeks 5-8 trend)")
ax.fill_between(fx, [f["low_approx_95"] for f in fc], [f["high_approx_95"] for f in fc],
                color=AMBER, alpha=0.25, label="Approx. 95% interval")
ax.set_xlabel("Week since launch"); ax.set_ylabel("Night orders")
ax.set_title("Night demand has stabilised at ~3,500 orders/week", loc="left", fontweight="bold")
ax.legend(frameon=False, fontsize=8)
save(fig, "forecast.png")

print("charts:", sorted(p.name for p in CH.glob("*.png")))
