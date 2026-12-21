#!/usr/bin/env python3
"""Build dashboard/index.html — self-contained, no server or CDN needed.

Data: outputs/dashboard_aggregate.csv (city x hour band x week x experiment
group, since launch) + outputs/metrics.json, embedded as JSON.
Night store cost is allocated per night order at the city-specific overall
rate (Rs5,15,200 per city / that city's night orders) so filtered slices
stay comparable; the unfiltered night figure reconciles to -Rs21.52/order.
"""
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
agg = pd.read_csv(ROOT / "outputs" / "dashboard_aggregate.csv")
metrics = json.loads((ROOT / "outputs" / "metrics.json").read_text())

# repeat rate by city and by experiment group (from cleaned delivered orders)
delivered = pd.read_csv(ROOT / "outputs" / "cleaned_delivered_orders.csv.gz",
                        usecols=["customer_id", "city_clean", "is_night",
                                 "since_launch", "experiment_group"])
night = delivered[delivered["since_launch"] & delivered["is_night"]]
def repeat_rate(frame):
    counts = frame.groupby("customer_id").size()
    return {"customers": int(len(counts)),
            "repeat_pct": float((counts >= 2).mean() * 100) if len(counts) else None}
repeat = {"overall": repeat_rate(night),
          "by_city": {c: repeat_rate(g) for c, g in night.groupby("city_clean")},
          "by_group": {g: repeat_rate(f) for g, f in night.groupby("experiment_group")}}

store_rate = {city: 515200 / v["orders"]
              for city, v in metrics["answers"]["q7_city_night_margin"].items()}

payload = {"rows": agg.to_dict("records"), "metrics": metrics,
           "repeat": repeat, "store_rate_per_night_order": store_rate}

html = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Zippto Night Owl — Dashboard</title>
<style>
:root{--navy:#1b2a4a;--teal:#0e7c7b;--amber:#e8a33d;--red:#c0392b;--bg:#f4f6fa;--card:#fff;--muted:#5a6577}
*{box-sizing:border-box}body{margin:0;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:var(--bg);color:var(--navy)}
header{background:var(--navy);color:#fff;padding:22px 28px}header h1{margin:0 0 6px;font-size:24px}
header p{margin:0;color:#c9d4e8;max-width:900px;line-height:1.45}
main{max-width:1180px;margin:0 auto;padding:20px}
.filters{display:flex;flex-wrap:wrap;gap:12px;background:var(--card);border-radius:12px;padding:16px;box-shadow:0 1px 4px rgba(27,42,74,.08)}
.filters label{font-size:13px;font-weight:600;color:var(--muted);display:flex;flex-direction:column;gap:5px}
select{padding:8px 10px;border:1px solid #d5dce6;border-radius:8px;font-size:14px;background:#fff;color:var(--navy)}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin:16px 0}
.kpi{background:var(--card);border-radius:12px;padding:16px;box-shadow:0 1px 4px rgba(27,42,74,.08)}
.kpi .label{font-size:12px;font-weight:700;letter-spacing:.04em;text-transform:uppercase;color:var(--muted)}
.kpi .value{font-size:24px;font-weight:800;margin-top:6px}.kpi .sub{font-size:12px;color:var(--muted);margin-top:4px}
.neg{color:var(--red)}.pos{color:var(--teal)}
.card{background:var(--card);border-radius:12px;padding:18px;box-shadow:0 1px 4px rgba(27,42,74,.08);margin-bottom:16px}
.card h2{margin:0 0 12px;font-size:17px}
table{width:100%;border-collapse:collapse;font-size:14px}th,td{padding:8px;text-align:right;border-bottom:1px solid #e4eaf2}
th:first-child,td:first-child{text-align:left}th{background:var(--navy);color:#fff}
.bar-row{display:grid;grid-template-columns:150px 1fr 90px;gap:10px;align-items:center;margin:7px 0;font-size:13px}
.bar-track{background:#eef2f7;border-radius:6px;height:18px;position:relative}
.bar{height:18px;border-radius:6px;background:var(--teal)}.bar.negbar{background:var(--red)}
.ask{display:flex;gap:10px;flex-wrap:wrap}.ask input{flex:1;min-width:260px;padding:11px;border:1px solid #d5dce6;border-radius:8px;font-size:15px}
button{background:var(--teal);color:#fff;border:0;border-radius:8px;padding:11px 18px;font-size:15px;font-weight:700;cursor:pointer}
.chip{background:#eef2f7;color:var(--navy);font-weight:600;font-size:13px;padding:8px 12px}
#answer{background:#fff4e0;border:1px solid var(--amber);border-radius:10px;padding:14px;margin-top:12px;line-height:1.55;display:none}
footer{color:var(--muted);font-size:13px;line-height:1.55;padding:0 4px 24px}
</style></head><body>
<header><h1>Zippto Night Owl — are late-night orders making or losing money?</h1>
<p>Since launch (28 Sep – 22 Nov 2026), cleaned delivered orders. Night = 00:00–04:00 IST.
Headline: night contribution <b>−₹21.52/order</b> vs day <b>+₹97.17/order</b>; Bengaluru near
breakeven, Hyderabad/Gurugram deeply negative; free delivery lifts orders +14.85% but decays to
~0% by week 8 and reduces contribution per assigned user.</p></header>
<main>
<section class="filters">
<label>City<select id="f-city"><option value="">All cities</option></select></label>
<label>Hour band<select id="f-band"><option value="">All hour bands</option></select></label>
<label>Week (starting)<select id="f-week"><option value="">All weeks</option></select></label>
<label>Experiment group<select id="f-group"><option value="">Both groups</option>
<option value="free_delivery">Free delivery</option><option value="control">Control</option></select></label>
</section>
<section class="kpis" id="kpis"></section>
<section class="card"><h2>Contribution per order by hour band (current filter)</h2><div id="bars"></div></section>
<section class="card"><h2>Drill-down: city × hour band</h2><div style="overflow-x:auto"><table id="drill"></table></div></section>
<section class="card"><h2>Ask the data</h2>
<div class="ask"><input id="q" placeholder="e.g. Which city loses most per night order?">
<button id="ask-btn">Ask</button></div>
<div style="margin-top:10px;display:flex;gap:8px;flex-wrap:wrap">
<button class="chip">Which city loses most per night order?</button>
<button class="chip">Did free delivery work?</button>
<button class="chip">What is the night repeat rate?</button>
<button class="chip">Night vs day AOV and on-time?</button>
<button class="chip">Forecast next 4 weeks</button>
<button class="chip">Do night users order more in the day?</button>
</div><div id="answer"></div></section>
<footer>Method: net revenue = 22% × (GMV − discount) + delivery fee; contribution = net revenue
− rider cost by IST hour − ₹7 packaging − night store cost. Night store cost (₹2,300 × 16 stores
× 56 nights = ₹20,60,800) is allocated per night order at the city-specific overall rate so
filtered slices stay comparable; unfiltered night contribution reconciles to −₹21.52/order.
Repeat rate is shown for the selected city/group (all weeks). Source: analysis.py →
outputs/dashboard_aggregate.csv. Full report, SQL and answer table are in the repo.</footer>
</main>
<script>
const DATA = __PAYLOAD__;
const rows = DATA.rows, M = DATA.metrics, A = M.answers;
const fmt = (x,d=2)=>x.toLocaleString('en-IN',{minimumFractionDigits:d,maximumFractionDigits:d});
const rs = (x,d=2)=>'₹'+fmt(x,d);
function fill(id, vals){const s=document.getElementById(id);
  [...new Set(vals)].sort().forEach(v=>{const o=document.createElement('option');o.value=v;o.textContent=v;s.appendChild(o);});}
fill('f-city', rows.map(r=>r.city_clean)); fill('f-band', rows.map(r=>r.hour_band));
fill('f-week', rows.map(r=>r.week_label));
const bandOrder=['00-04 Night','06-10 Morning','10-14 Midday','14-18 Afternoon','18-22 Evening','22-24 Late evening'];
function selected(){const c=document.getElementById('f-city').value,b=document.getElementById('f-band').value,
  w=document.getElementById('f-week').value,g=document.getElementById('f-group').value;
  return rows.filter(r=>(!c||r.city_clean===c)&&(!b||r.hour_band===b)&&(!w||r.week_label===w)&&(!g||r.experiment_group===g));}
function summarise(rs_){const s={orders:0,gmv:0,refunds:0,pre:0,on:0,store:0};
  rs_.forEach(r=>{s.orders+=r.orders;s.gmv+=r.gmv;s.refunds+=r.refunds;s.pre+=r.pre_store;s.on+=r.on_time_orders;
    if(r.hour_band==='00-04 Night')s.store+=r.orders*DATA.store_rate_per_night_order[r.city_clean];});
  s.aov=s.orders?s.gmv/s.orders:0;s.contrib=s.orders?(s.pre-s.store)/s.orders:0;
  s.ontime=s.orders?100*s.on/s.orders:0;s.refundRate=s.gmv?100*s.refunds/s.gmv:0;s.netGmv=s.gmv-s.refunds;return s;}
function render(){const sel=selected(),s=summarise(sel);
  const city=document.getElementById('f-city').value,group=document.getElementById('f-group').value;
  let rep=DATA.repeat.overall,repLabel='all night customers';
  if(city){rep=DATA.repeat.by_city[city];repLabel=city+' night customers';}
  if(group){rep=DATA.repeat.by_group[group];repLabel=group.replace('_',' ')+' night customers';}
  const kpis=[['Orders',fmt(s.orders,0),'in selected slice'],['GMV',rs(s.gmv,0),'net '+rs(s.netGmv,0)],
    ['AOV',rs(s.aov),'GMV per order'],
    ['Contribution / order','<span class="'+(s.contrib<0?'neg':'pos')+'">'+rs(s.contrib)+'</span>','after night store allocation'],
    ['On-time',fmt(s.ontime)+'%','within promised minutes'],['Refund rate',fmt(s.refundRate)+'%','refunded GMV / GMV'],
    ['Night repeat rate',fmt(rep.repeat_pct)+'%','≥2 night orders · '+repLabel]];
  document.getElementById('kpis').innerHTML=kpis.map(k=>'<div class="kpi"><div class="label">'+k[0]+
    '</div><div class="value">'+k[1]+'</div><div class="sub">'+k[2]+'</div></div>').join('');
  // bars by band (ignore band filter for context, keep other filters)
  const c=document.getElementById('f-city').value,w=document.getElementById('f-week').value,g=document.getElementById('f-group').value;
  const base=rows.filter(r=>(!c||r.city_clean===c)&&(!w||r.week_label===w)&&(!g||r.experiment_group===g));
  const byBand=bandOrder.map(b=>({b,s:summarise(base.filter(r=>r.hour_band===b))})).filter(x=>x.s.orders>0);
  const max=Math.max(...byBand.map(x=>Math.abs(x.s.contrib)),1);
  document.getElementById('bars').innerHTML=byBand.map(x=>'<div class="bar-row"><div>'+x.b+'</div>'+
    '<div class="bar-track"><div class="bar'+(x.s.contrib<0?' negbar':'')+'" style="width:'+
    Math.max(2,100*Math.abs(x.s.contrib)/max)+'%"></div></div><div>'+rs(x.s.contrib)+'</div></div>').join('');
  // drill-down city x band
  const cities=[...new Set(sel.map(r=>r.city_clean))].sort();
  let html='<tr><th>City</th><th>Hour band</th><th>Orders</th><th>AOV</th><th>Contribution/order</th><th>On-time</th><th>Refund rate</th></tr>';
  cities.forEach(city=>bandOrder.forEach(b=>{const cell=sel.filter(r=>r.city_clean===city&&r.hour_band===b);
    if(!cell.length)return;const cs=summarise(cell);
    html+='<tr><td>'+city+'</td><td>'+b+'</td><td>'+fmt(cs.orders,0)+'</td><td>'+rs(cs.aov)+
      '</td><td class="'+(cs.contrib<0?'neg':'pos')+'">'+rs(cs.contrib)+'</td><td>'+fmt(cs.ontime)+
      '%</td><td>'+fmt(cs.refundRate)+'%</td></tr>';}));
  document.getElementById('drill').innerHTML=html;}
['f-city','f-band','f-week','f-group'].forEach(id=>document.getElementById(id).addEventListener('change',render));
render();
// ---- ask the data (rule-based over the same aggregates) ----
function answer(q){q=q.toLowerCase();const city=A.q7_city_night_margin;
  const cities=Object.keys(city);const named=cities.find(c=>q.includes(c.toLowerCase()));
  if(named&&(q.includes('margin')||q.includes('contribution')||q.includes('lose')||q.includes('profit')||q.includes('night')))
    return named+' night contribution is '+rs(city[named].per_order)+' per order ('+fmt(city[named].orders,0)+
      ' night orders, '+fmt(city[named].orders_per_store_night,1)+' orders/store-night vs breakeven '+
      fmt(city[named].breakeven_orders_per_store_night,1)+'). AOV '+rs(city[named].aov)+', on-time '+
      fmt(city[named].on_time_pct)+'%, refund rate '+fmt(city[named].refund_rate_pct)+'%.';
  if(q.includes('worst')||q.includes('most negative')||q.includes('loses most')||q.includes('lose most'))
    return 'Hyderabad loses most per night order: '+rs(city.Hyderabad.per_order)+', then Gurugram '+
      rs(city.Gurugram.per_order)+', Mumbai '+rs(city.Mumbai.per_order)+', Bengaluru '+rs(city.Bengaluru.per_order)+
      '. Every city runs 4 night stores, but Hyderabad gets only 22.6 orders/store-night vs Bengaluru 45.0.';
  if(q.includes('free')||q.includes('experiment')||q.includes('lift'))
    return 'Free delivery lifted night orders per assigned user by +14.85% (0.7467 vs 0.6501, p<0.001), but conversion '+
      'barely moved (+0.35pp, p=0.38), AOV was unchanged, the lift decayed from +36.6% in week 1 to ~0% in week 8, and '+
      'pre-store contribution per assigned user fell by ₹12.48 (p<0.001). It buys frequency from existing night users, '+
      'not new customers, and does not pay for itself.';
  if(q.includes('repeat')||q.includes('habit'))
    return 'Night repeat rate is '+fmt(A.q8_night_repeat_rate_pct)+'% — '+fmt(A.q8_repeat_customers,0)+' of '+
      fmt(A.q8_night_customers,0)+' night customers placed 2+ night orders since launch. Strong within-night habit; '+
      'but no daytime halo (see below).';
  if(q.includes('forecast')||q.includes('next'))
    return 'Post-novelty demand is flat at ~3,500 night orders/week. Next 4 weeks forecast: '+
      M.forecast_4wk.map(f=>fmt(f.night_orders_point,0)).join(', ')+' orders/week (approx. 95% interval ±~150), '+
      'assuming no price or footprint change.';
  if(q.includes('day')&&(q.includes('more')||q.includes('halo')||q.includes('night users')))
    return 'No halo found: night users placed 3.439 day orders since launch vs 3.437 for non-night users, from similar '+
      'baselines. The experiment effect on day orders is +0.033/user (p=0.28). Nights must pay for themselves.';
  if(q.includes('aov')||q.includes('basket')||q.includes('on-time')||q.includes('on time'))
    return 'Night AOV is '+rs(A.q4_aov_night)+' vs day '+rs(A.q4_aov_day)+' (−17%). On-time is better at night: '+
      fmt(A.q5_on_time_pct_night)+'% vs '+fmt(A.q5_on_time_pct_day)+'%. Refund rate is worse at night: '+
      fmt(A.q9_refund_rate_pct_night)+'% vs '+fmt(A.q9_refund_rate_pct_day)+'%.';
  if(q.includes('breakeven')||q.includes('break even')||q.includes('break-even'))
    return 'Breakeven is ~47.2 orders per store-night at current basket/fee (₹2,300 store cost ÷ ₹48.71 pre-store '+
      'contribution). Today: Bengaluru 45.0, Mumbai 40.1, Gurugram 23.4, Hyderabad 22.6.';
  if(q.includes('margin')||q.includes('contribution')||q.includes('profit')||q.includes('lose')||q.includes('money'))
    return 'Night contribution is '+rs(A.q6_contribution_per_order_night)+' per order (−₹6.32 lakh over 8 weeks) vs day '+
      rs(A.q6_contribution_per_order_day)+'. Night orders earn +₹48.71 before store cost; the 16-store footprint '+
      'costs ₹70.23/order. Shrink Hyderabad/Gurugram and end blanket free delivery.';
  if(q.includes('order')||q.includes('share')||q.includes('gmv'))
    return 'Since launch: 173,726 delivered orders, of which 29,343 (16.89%) are night orders. Net GMV by city: '+
      'Bengaluru ₹3.21 crore, Mumbai ₹2.92 crore, Gurugram ₹1.70 crore, Hyderabad ₹1.68 crore.';
  return 'I can answer from this dataset about: city margin (try naming a city), free delivery / experiment lift, '+
    'repeat rate, AOV and on-time, breakeven, forecast, daytime halo, orders and GMV. Try one of the example questions.';}
function ask(){const q=document.getElementById('q').value.trim();if(!q)return;
  const el=document.getElementById('answer');el.style.display='block';el.textContent=answer(q);}
document.getElementById('ask-btn').addEventListener('click',ask);
document.getElementById('q').addEventListener('keydown',e=>{if(e.key==='Enter')ask();});
document.querySelectorAll('.chip').forEach(b=>b.addEventListener('click',()=>{
  document.getElementById('q').value=b.textContent;ask();}));
</script></body></html>
"""

out = ROOT / "dashboard" / "index.html"
out.parent.mkdir(exist_ok=True)
out.write_text(html.replace("__PAYLOAD__", json.dumps(payload)))
print("dashboard written", out.stat().st_size, "bytes")
