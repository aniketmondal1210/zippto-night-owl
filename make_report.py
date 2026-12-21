#!/usr/bin/env python3
"""Build report/Zippto_Night_Owl_Report.pdf and report/CFO_Memo.pdf.

Reads outputs/metrics.json (produced by analysis.py) and charts/*.png
(produced by make_charts.py). Requires reportlab.
"""
import json
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph,
                                SimpleDocTemplate, Spacer, Table, TableStyle)

ROOT = Path(__file__).resolve().parent
M = json.loads((ROOT / "outputs" / "metrics.json").read_text())
A, E, Q = M["answers"], M["experiment"], M["quality"]

for name, file in [("DejaVu", "DejaVuSans.ttf"), ("DejaVu-Bold", "DejaVuSans-Bold.ttf"),
                   ("DejaVu-Oblique", "DejaVuSans-Oblique.ttf")]:
    path = Path("/usr/share/fonts/truetype/dejavu") / file
    if path.exists():
        pdfmetrics.registerFont(TTFont(name, str(path)))
FONT = "DejaVu" if "DejaVu" in pdfmetrics.getRegisteredFontNames() else "Helvetica"
BOLD = "DejaVu-Bold" if "DejaVu-Bold" in pdfmetrics.getRegisteredFontNames() else "Helvetica-Bold"

NAVY = colors.HexColor("#1b2a4a"); TEAL = colors.HexColor("#0e7c7b")
AMBER = colors.HexColor("#e8a33d"); LIGHT = colors.HexColor("#eef2f7")
RED = colors.HexColor("#c0392b"); GREY = colors.HexColor("#5a6577")

ss = getSampleStyleSheet()
def style(name, **kw):
    base = kw.pop("parent", ss["Normal"])
    kw.setdefault("fontName", FONT); kw.setdefault("textColor", NAVY)
    return ParagraphStyle(name, parent=base, leading=kw.pop("leading", 15), **kw)
S = {
    "title": style("title", fontName=BOLD, fontSize=24, leading=29),
    "subtitle": style("subtitle", fontSize=12, leading=17, textColor=GREY),
    "h1": style("h1", fontName=BOLD, fontSize=15, leading=19, spaceBefore=14, spaceAfter=6),
    "h2": style("h2", fontName=BOLD, fontSize=12, leading=16, spaceBefore=10, spaceAfter=4),
    "body": style("body", fontSize=10.5, leading=15.5, spaceAfter=6, alignment=TA_LEFT),
    "small": style("small", fontSize=9, leading=13, textColor=GREY, spaceAfter=4),
    "cell": style("cell", fontSize=9.5, leading=13),
    "cellb": style("cellb", fontName=BOLD, fontSize=9.5, leading=13),
    "cellw": style("cellw", fontName=BOLD, fontSize=9.5, leading=13, textColor=colors.white),
    "callout": style("callout", fontSize=11, leading=16),
}


def P(text, s="body"):
    return Paragraph(text, S[s])


def table(data, widths, header=True, align_right_from=1):
    rows = []
    for i, row in enumerate(data):
        rows.append([Paragraph(str(c), S["cellw"] if i == 0 and header else S["cell"])
                     for c in row])
    t = Table(rows, colWidths=widths, repeatRows=1 if header else 0)
    cmds = [("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LINEBELOW", (0, 0), (-1, -2), 0.4, colors.HexColor("#d5dce6"))]
    if header:
        cmds += [("BACKGROUND", (0, 0), (-1, 0), NAVY),
                 ("TEXTCOLOR", (0, 0), (-1, 0), colors.white)]
    for r in range(1, len(data)):
        if r % 2 == 0:
            cmds.append(("BACKGROUND", (0, r), (-1, r), LIGHT))
    t.setStyle(TableStyle(cmds))
    # header text must be white: rebuild header paragraphs with white style
    return t


def callout(text):
    t = Table([[Paragraph(text, S["callout"])]], colWidths=[170 * mm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fff4e0")),
                           ("BOX", (0, 0), (-1, -1), 0.8, AMBER),
                           ("LEFTPADDING", (0, 0), (-1, -1), 10),
                           ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                           ("TOPPADDING", (0, 0), (-1, -1), 8),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
    return t


def img(name, width=170 * mm):
    from PIL import Image as PILImage
    path = ROOT / "charts" / name
    with PILImage.open(path) as im:
        w, h = im.size
    return Image(str(path), width=width, height=width * h / w)


def footer(canvas, doc):
    canvas.saveState()
    canvas.setFont(FONT, 8); canvas.setFillColor(GREY)
    canvas.drawString(15 * mm, 12 * mm, "Zippto Night Owl — data analysis report")
    canvas.drawRightString(195 * mm, 12 * mm, f"Page {doc.page}")
    canvas.restoreState()


def rs(x, dec=2):
    return f"₹{x:,.{dec}f}"


story = []
story += [Spacer(1, 18 * mm),
          P("Zippto Night Owl", "title"),
          P("Are late-night orders making or losing money?", "subtitle"),
          Spacer(1, 6 * mm),
          callout("<b>Decision: keep nights, but shrink and reprice them.</b> "
                  "Night orders lose <b>₹21.52 per order</b> after night store costs "
                  "(₹6.32 lakh over 8 weeks), so the CFO is right about the current model. "
                  "But Bengaluru is near breakeven, repeat behaviour is strong (85.7%), and "
                  "service is better at night — the loss is concentrated in Hyderabad and "
                  "Gurugram's store footprint and in blanket free delivery. End free delivery, "
                  "consolidate or pause night stores in Hyderabad/Gurugram, and re-test "
                  "Bengaluru + Mumbai against explicit breakeven thresholds."),
          Spacer(1, 5 * mm),
          P("Scope: 16 weeks, 3 Aug – 22 Nov 2026; night delivery since 28 Sep 2026 "
            "(8 weeks, 56 nights). Night = 00:00–04:00 IST. All figures are on cleaned, "
            "delivered orders; refunds are linked back to the original order. "
            "Reproducible code: <b>analysis.py</b> (pandas), <b>sql/answers.sql</b> "
            "(verified in DuckDB), <b>notebooks/zippto_night_owl.ipynb</b>. "
            "Dashboard: <b>dashboard/index.html</b>.", "small")]

story += [P("Headline numbers since launch", "h1"),
          table([["Metric", "Night (00:00–04:00)", "Day"],
                 ["Orders", "29,343 (16.89% of orders)", "144,383"],
                 ["AOV (GMV)", rs(A["q4_aov_night"]), rs(A["q4_aov_day"])],
                 ["On-time %", f"{A['q5_on_time_pct_night']:.2f}%", f"{A['q5_on_time_pct_day']:.2f}%"],
                 ["Refund rate (refunded GMV / GMV)", f"{A['q9_refund_rate_pct_night']:.2f}%",
                  f"{A['q9_refund_rate_pct_day']:.2f}%"],
                 ["Contribution per order", f"<b>{rs(A['q6_contribution_per_order_night'])}</b>",
                  f"<b>{rs(A['q6_contribution_per_order_day'])}</b>"],
                 ["Total contribution (8 weeks)", "−₹6,31,513", "₹1,40,30,314"]],
                [62 * mm, 54 * mm, 54 * mm]),
          Spacer(1, 3 * mm),
          P("Night baskets are 17% smaller, riders cost ₹58 vs ~₹35, and keeping 16 stores "
            "open all night costs ₹70.23 per night order at current volume. Better on-time "
            "performance (80.3% vs 66.6%) shows operations are not the problem — density is.")]

# --- Answer table ---
story += [P("The 12 questions — answer table", "h1"),
          P("Each answer below is produced by the numbered query in <b>sql/answers.sql</b> "
            "and reproduced in full, with its query, in <b>ANSWER_TABLE.md</b>.", "small")]
answers_rows = [
    ["#", "Question", "Answer"],
    ["1", "Delivered orders after cleaning (16 weeks)", "<b>316,981</b>"],
    ["2", "Net GMV by city since launch, ranked",
     "1. Bengaluru ₹3,21,23,771.74 · 2. Mumbai ₹2,91,64,027.49 · "
     "3. Gurugram ₹1,70,17,372.66 · 4. Hyderabad ₹1,68,15,852.52"],
    ["3", "Night share of orders since launch", "<b>16.89%</b> (29,343 / 173,726)"],
    ["4", "AOV night vs day", "<b>₹475.08 vs ₹575.30</b>"],
    ["5", "On-time % night vs day", "<b>80.31% vs 66.58%</b>"],
    ["6", "Contribution per order night vs day", "<b>−₹21.52 vs +₹97.17</b>"],
    ["7", "Most negative city per night order", "<b>Hyderabad (−₹52.14)</b>"],
    ["8", "Night repeat rate (≥2 night orders)", "<b>85.72%</b> (7,687 / 8,968)"],
    ["9", "Refund rate night vs day", "<b>2.72% vs 1.81%</b>"],
    ["10", "Duplicate rows removed", "<b>3,702</b>"],
    ["11", "Raw rows in UTC", "<b>102,224</b>"],
    ["12", "Experiment: night orders/assigned user",
     "<b>Free delivery 0.7467 vs control 0.6501; lift +14.85%</b>"],
]
story += [table(answers_rows, [10 * mm, 62 * mm, 98 * mm])]

# --- M1 Data quality ---
story += [P("M1 · Data quality: what was wrong and what I did", "h1"),
          P(f"Raw orders: {Q['raw_rows']:,} rows. After deduplication: {Q['rows_after_dedupe']:,}. "
            f"After removing test orders: {Q['rows_after_test_removal']:,} "
            f"({Q['status_clean']['DELIVERED']:,} delivered, {Q['status_clean']['CANCELLED']:,} cancelled, "
            f"{Q['status_clean']['REFUNDED']:,} refund rows).")]
dq = [["Issue", "Rows affected", "Fix"],
      ["Duplicate order rows", "3,702 extra rows (3,702 order_ids appear twice)",
       "Dedupe by <b>order_id</b>. Exact-duplicate removal finds only 1,133 — the rest differ "
       "only in city spelling and/or UTC-vs-IST representation of the same instant."],
      ["Mixed UTC / IST timestamps", "102,224 rows (30.0%, all legacy_pos, 'Z' suffix)",
       "legacy_pos converted UTC → IST (+5:30); app rows taken as IST. Taking UTC at face "
       "value would move ~8,800 true night orders out of the window and pull ~3,300 day "
       "orders in (delivered, since launch)."],
      ["City spellings", "102,359 rows non-canonical; 13 variants → 4 cities",
       "Trim whitespace first ('bengaluru ' and 'hyderabad ' carry a trailing space — "
       "20,665 rows), then map Bombay→Mumbai, Bangalore/BLR→Bengaluru, Gurgaon→Gurugram, "
       "Hyd→Hyderabad, lower-case variants. Validated: cleaned city then matches store "
       "city and customer city for every order."],
      ["Refunds as negative rows", "10,005 clean refund rows, ₹33,74,553 total",
       "Link by stripping '-R' from order_id; attribute refund to the original order's "
       "city/night/week. Refund rows are timestamped exactly 6 hours after the order, so "
       "classifying by their own timestamp would corrupt night/day and launch cut-offs. "
       "All 10,005 link to a delivered order."],
      ["Test orders", "917 raw rows (900 after dedupe), customer C_TEST_QA, ₹1 GMV",
       "Removed via is_test after dedupe (17 test rows were themselves duplicates, so "
       "order of operations matters for the reconciliation)."],
      ["Cancelled orders", "8,661 clean rows",
       "Excluded from delivered-order metrics; cancellation rate since launch is higher "
       "at night (4.1% of delivered+cancelled) than day (2.5%) — worth an ops look."],
      ["Missing delivered_minutes", "18,921 raw rows",
       "Exactly the cancelled + refunded rows; no delivered order is missing it, so "
       "on-time % needs no imputation."],
      ["No orders 04:00–06:00", "0 delivered orders in hours 4–5, all 16 weeks",
       "Not an error: the service simply does not operate then. 'Day' is effectively "
       "06:00–24:00."],
      ["Store-nights with no orders", "0 of 896 store-nights since launch (min 10 orders)",
       "Night store cost is still charged for all 16 stores × 56 nights, as specified; "
       "the 'including empty store-nights' clause is satisfied but changes nothing."]]
story += [table(dq, [38 * mm, 42 * mm, 90 * mm])]

# --- M2 Unit economics ---
n, d = A["q6_detail"]["night"], A["q6_detail"]["day"]
story += [P("M2 · Unit economics: the store, not the order, loses the money", "h1"),
          P("Net revenue = 22% × (GMV − discount) + delivery fee. Contribution = net revenue "
            "− rider cost (by IST hour) − ₹7 packaging − night store cost (night only)."),
          img("margin_waterfall.png"),
          P(f"A night order contributes <b>+{rs(n['pre_store_per_order'])}</b> before store cost. "
            f"Keeping 16 stores open costs ₹20,60,800 over 56 nights = {rs(n['store_cost_per_order'])} "
            f"per night order at 29,343 orders, leaving <b>{rs(n['per_order'])}</b>. "
            "Breakeven needs ~47.2 orders per store-night vs 32.7 today (+44%), or roughly "
            "₹98 more GMV per night order at current discount rates, or a ₹21.52 higher "
            "effective delivery fee. A refund-adjusted sensitivity (goods margin on "
            f"net-of-refund GMV) makes night {rs(A['q6_detail']['night_refund_adjusted_per_order'])} "
            f"and day {rs(A['q6_detail']['day_refund_adjusted_per_order'])} — same conclusion."),
          img("city_margin.png"),
          P("<b>City split is the story.</b> Every city runs 4 night stores, but Bengaluru "
            "gets 45.0 orders/store-night and Hyderabad only 22.6. Bengaluru (−₹1.77/order) "
            "needs just +3.6% volume to break even; Mumbai (−₹9.41) needs +19.6%; Gurugram "
            "and Hyderabad need volume to more than double at 4 stores. AOV, on-time % and "
            "refund rates are similar across cities — this is a density/footprint problem, "
            "not a city execution problem. Only one store (SBEN01) is contribution-positive "
            "at night."),
          img("hour_band_margin.png"),
          P("Every daytime band earns ₹90–98/order; the 22:00–24:00 band earns ₹90.02 despite "
            "the higher ₹42 rider cost, because it carries no night store cost and day-sized "
            "baskets. The 00:00–04:00 band is the only loss-making window.")]

# --- M4 Experiment ---
conv, orders_u, contrib_u = E["conversion_pct"], E["night_orders_per_user"], E["night_pre_store_contribution_per_user"]
story += [P("M4 · Experiment readout: free delivery buys frequency, not customers — and loses money", "h1"),
          P("<b>Randomisation check:</b> 21,098 free-delivery vs 20,902 control users; city mix "
            "within 0.5pp in every city; pre-launch orders/user 3.408 vs 3.414 (p=0.83) and "
            "pre-launch GMV/user within ₹11 (p=0.53). Assignment looks clean. Delivery fee "
            "confirms treatment: night orders pay ₹0 (free) vs ₹25 (control); day orders pay "
            "₹15 in both groups. Analysis is intention-to-treat per assigned user."),
          table([["Outcome (since launch)", "Free delivery", "Control", "Effect (95% CI)"],
                 ["Night orders / assigned user", "0.7467", "0.6501",
                  f"+0.0966 (+0.0670 to +0.1262), p&lt;0.001; lift +14.85%"],
                 ["Conversion (≥1 night order)", f"{conv['free_delivery']:.2f}%", f"{conv['control']:.2f}%",
                  f"+{conv['diff']:.2f}pp ({conv['ci_low']:.2f} to {conv['ci_high']:.2f}), p={conv['p_value']:.2f} — n.s."],
                 ["Orders per night user", "3.47", "3.07", "Frequency drives the lift"],
                 ["Night AOV", rs(E["aov_night_by_group"]["free_delivery"]),
                  rs(E["aov_night_by_group"]["control"]), "No change"],
                 ["Night GMV / assigned user", "₹355.09", "₹308.51", "+₹46.57 (+₹32.03 to +₹61.11)"],
                 ["Pre-store contribution / assigned user", "₹27.82", "₹40.30",
                  "<b>−₹12.48 (−₹14.16 to −₹10.80), p&lt;0.001</b>"],
                 ["Day orders / assigned user", "3.454", "3.421", "+0.033 (−0.026 to +0.091), p=0.28 — n.s."]],
                [58 * mm, 32 * mm, 32 * mm, 48 * mm]),
          Spacer(1, 3 * mm),
          img("experiment_lift_decay.png"),
          P("<b>Novelty effect:</b> lift falls from +36.6% in week 1 to −0.0% in week 8 "
            f"(trend {E['novelty_trend']['lift_slope_pp_per_week']:.1f}pp/week, "
            f"p={E['novelty_trend']['p_value']:.3f}). The +14.85% headline therefore overstates "
            "the steady-state effect; by the last two weeks free delivery is buying almost "
            "no extra orders while still waiving ₹25 on every one. Waiving the fee on "
            "inframarginal orders is why contribution per assigned user falls even as orders "
            "rise. <b>Counterfactual:</b> charging everyone ₹25 (control behaviour scaled to "
            "all users) implies ~27,300 night orders and a night loss of ~₹3.7 lakh instead "
            "of ₹6.3 lakh — Bengaluru turns profitable (+₹7.90/order), Mumbai reaches "
            "breakeven (−₹0.74), Hyderabad/Gurugram remain deeply negative on footprint alone."),
          P("<b>Could the experiment result be wrong?</b> The order lift is statistically "
            "solid, but three caveats matter: (1) novelty decay means the 8-week average is "
            "not the long-run effect; (2) per-order AOV/margin comparisons condition on "
            "ordering, so I report per-assigned-user effects for causal claims; "
            "(3) spillovers (users ordering to a partner's address, rider capacity shared "
            "across groups) would bias effects toward zero, which would only strengthen "
            "the 'free delivery does not pay' conclusion.")]

# --- M5 Dashboard + bonus ---
halo = {bool(r["night_user"]): r for r in M["halo"]}
fc = M["forecast_4wk"]
story += [P("M5 · Dashboard", "h1"),
          P("<b>dashboard/index.html</b> is a self-contained interactive dashboard (no server "
            "needed) with orders, GMV, AOV, contribution per order, repeat proxy, on-time % "
            "and refund rate, filtered by <b>city, hour band, week and experiment group</b>, "
            "with a drill-down table by city × hour band and an <b>ask-the-data</b> box that "
            "answers plain-English questions from the same aggregates. Night store cost is "
            "allocated to night orders in the selected slice so filtered margin stays honest. "
            "It is built from outputs/dashboard_aggregate.csv, generated by analysis.py."),
          P("Bonus · Do night users order more in the day? Forecast", "h1"),
          P(f"<b>No halo found.</b> Night users placed {halo[True]['day_orders_since']:.3f} day "
            f"orders since launch vs {halo[False]['day_orders_since']:.3f} for non-night users, "
            f"from similar pre-launch baselines ({halo[True]['pre_orders']:.3f} vs "
            f"{halo[False]['pre_orders']:.3f}). The experiment agrees: free delivery's effect on "
            "day orders is +0.033/user (p=0.28). Growth's 'habit' claim is true within nights "
            "(85.7% repeat) but there is no evidence yet that it spills into daytime."),
          img("forecast.png"),
          P("Post-novelty demand (weeks 5–8) is flat at ~3,500 night orders/week. A linear "
            "trend on those weeks forecasts " +
            ", ".join(f"{f['night_orders_point']:,.0f}" for f in fc) +
            " orders over the next 4 weeks (approx. 95% intervals ±~150/week). This assumes "
            "no price, footprint or marketing change; ending free delivery would shift the "
            "level down toward the control rate (~13% fewer night orders) while improving "
            "margin per order.")]

# --- M6 CFO memo summary + M7 ---
story += [P("M6 · CFO memo", "h1"),
          P("The one-page memo is delivered separately as <b>report/CFO_Memo.pdf</b> and "
            "reproduced in the appendix. Decision: shrink and reprice nights; do not fund "
            "the current 16-store, free-delivery model."),
          P("M7 · AI judgment: where AI helped, how I checked it, where it was wrong", "h1"),
          P("<b>Helped:</b> AI (Muse) wrote the cleaning/analysis pipeline, SQL, charts, "
            "dashboard and this report draft, and profiled the raw files (value counts, "
            "duplicate patterns, timestamp formats) far faster than manual inspection."),
          P("<b>Checked:</b> every headline number was computed twice — once in pandas "
            "(analysis.py) and once in SQL run in DuckDB against the raw CSVs "
            "(sql/answers.sql) — and the two agree exactly on all 12 answers. Cleaning "
            "was validated by invariants: cleaned city matches store and customer city for "
            "all orders; all 10,005 refunds link to a delivered order; row counts reconcile "
            "340,249 → 336,547 → 335,647 → 316,981 delivered."),
          P("<b>Where it was wrong (twice, both caught by checks):</b> (1) The first duplicate "
            "check used exact-row duplicates and found 1,133 — missing 2,569 duplicates that "
            "differ only in city spelling or timestamp representation. Grouping by order_id "
            "fixed it (3,702). (2) The first city mapping silently left 'bengaluru ' and "
            "'hyderabad ' unmapped because of a trailing space, creating phantom fifth and "
            "sixth cities and wrecking the city margin ranking. A store-city mismatch check "
            "(20,665 rows) exposed it; trimming before mapping fixed it. Lesson: AI output "
            "needs invariant checks, not eyeballing — both errors produced plausible-looking "
            "tables."),
          P("Assumptions and limitations", "h1"),
          P("1) Headline margin follows the brief's literal build-up (GMV, not net-of-refund "
            "GMV); the refund-adjusted sensitivity is reported alongside and does not change "
            "the decision. 2) Day orders carry no store cost because none is provided; if "
            "daytime store costs were allocated, day margin would fall but the night-vs-day "
            "gap would remain large. 3) Store consolidation scenarios assume demand is "
            "retained; in practice fewer night stores mean longer rides, so treat savings as "
            "an upper bound and pilot before committing. 4) Costs are taken as given "
            "(22% goods margin, rider cost by hour, ₹2,300/store-night); no rider supply "
            "constraints, safety costs or marketing spend are in the data. 5) Eight weeks "
            "is short for habit/LTV claims; the repeat rate is encouraging but cohort "
            "retention beyond week 8 is unobserved.")]

doc = SimpleDocTemplate(str(ROOT / "report" / "Zippto_Night_Owl_Report.pdf"),
                        pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm,
                        topMargin=15 * mm, bottomMargin=16 * mm,
                        title="Zippto Night Owl — are late-night orders making or losing money?",
                        author="Aniket")
doc.build(story, onFirstPage=footer, onLaterPages=footer)
print("report built")

# ---------------- CFO memo (1 page) ----------------
memo = [P("CFO MEMO — Zippto Night Owl", "h1"),
        P("<b>Decision requested:</b> approve shrinking night delivery to a repriced, "
          "smaller footprint for a 4-week re-test, rather than continuing the current "
          "16-store model with blanket free delivery.", "body"),
        P("<b>The decision</b>", "h2"),
        P("1) <b>End blanket free night delivery</b> (charge the ₹25 fee; test targeted "
          "offers instead). 2) <b>Keep Bengaluru (4 stores) and Mumbai (4)</b>; consolidate "
          "Hyderabad and Gurugram from 4 night stores to 1–2 each, or pause them. "
          "3) Re-test for 4 weeks against breakeven thresholds (~47 orders/store-night at "
          "current basket and fee) and kill any city still below threshold.", "body"),
        P("<b>Evidence</b>", "h2"),
        P("• <b>Nights lose ₹21.52/order</b> (₹6.32 lakh in 8 weeks) vs day +₹97.17. "
          "Orders earn +₹48.71 before store cost; keeping 16 stores open costs "
          "₹70.23/order at current volume. Breakeven needs 47.2 orders/store-night "
          "vs 32.7 today.<br/>"
          "• <b>The loss is footprint, not execution.</b> Bengaluru −₹1.77/order "
          "(45.0/store-night, needs +3.6% volume), Mumbai −₹9.41, Gurugram −₹50.65, "
          "Hyderabad −₹52.14 (22.6/store-night). AOV, on-time % (80.3% night vs 66.6% day) "
          "and refund rates are similar across cities.<br/>"
          "• <b>Free delivery does not pay.</b> +14.85% night orders/user, but conversion "
          "is flat (+0.35pp, p=0.38), AOV unchanged, lift decays +36.6% (week 1) → ~0% "
          "(week 8), and contribution per assigned user falls ₹12.48 (p&lt;0.001) because "
          "we waive ₹25 on orders that would happen anyway. Charging everyone implies "
          "Bengaluru profitable and Mumbai at breakeven.", "body"),
        P("<b>What Growth gets right</b>", "h2"),
        P("Repeat behaviour is genuinely strong: 85.7% of night customers ordered 2+ times, "
          "and night service quality beats daytime. That is why this is shrink-and-reprice, "
          "not kill. But there is <b>no daytime halo yet</b>: night users' day orders "
          "(3.439) match non-night users' (3.437), so nights must pay for themselves.", "body"),
        P("<b>Risks</b>", "h2"),
        P("Consolidation may lose demand or lengthen rides (savings are an upper bound — "
          "pilot first); ending free delivery will cut night volume ~13% toward the control "
          "rate; 8 weeks is short for LTV claims; refund-adjusted margin is worse "
          "(−₹24.36/order). If the 4-week re-test misses breakeven in Bengaluru/Mumbai, "
          "close nights and redeploy the ₹20.6 lakh/8-week store cost.", "body")]
mdoc = SimpleDocTemplate(str(ROOT / "report" / "CFO_Memo.pdf"), pagesize=A4,
                         leftMargin=15 * mm, rightMargin=15 * mm,
                         topMargin=12 * mm, bottomMargin=12 * mm,
                         title="CFO Memo — Zippto Night Owl", author="Aniket")
mdoc.build(memo, onFirstPage=footer, onLaterPages=footer)
print("memo built")
