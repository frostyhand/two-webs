#!/usr/bin/env python3
"""Draw the user's 50-page check of the reviewers (seed 20261205) and build a local review page: each page's
screenshot beside the reviewer's reading, with agree / disagree buttons and a CSV export. Blind like the cards:
no stratum, flag or markup is shown. Screenshots are copied next to the page, which stays local (gitignored).

Usage: python analysis/audit_review.py results/WA-audit --n 50  -> results/WA-audit/review/index.html, review/draw.csv
"""
from __future__ import annotations

import argparse
import csv
import glob
import html
import json
import random
import shutil
from collections import defaultdict
from pathlib import Path

SEED = 20261205


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--n", type=int, default=50)
    a = ap.parse_args()
    d = Path(a.dir)
    sheet = {json.loads(x)["i"]: json.loads(x) for x in open(d / "sheet.jsonl") if x.strip()}
    judged = {}
    for f in sorted(glob.glob(str(d / "judged" / "*.csv"))):
        for r in csv.DictReader(open(f)):
            judged[int(r["i"])] = r
    # Readable pages only (a failed fetch has nothing to check); spread evenly across the six strata.
    by = defaultdict(list)
    for i, r in judged.items():
        if r["readable"].strip().lower() == "yes" and (d / "screens" / f"{i:03d}.png").exists():
            by[sheet[i]["stratum"]].append(i)
    rng = random.Random(SEED)
    strata = sorted(by)
    per = {s: a.n // len(strata) for s in strata}
    for s in strata[: a.n - sum(per.values())]:
        per[s] += 1
    draw = []
    for s in strata:
        pool = sorted(by[s])
        rng.shuffle(pool)
        draw += pool[: per[s]]
    rng.shuffle(draw)

    out = d / "review"
    (out / "img").mkdir(parents=True, exist_ok=True)
    with open(out / "draw.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["n", "i", "stratum"])
        for n, i in enumerate(draw, 1):
            w.writerow([n, i, sheet[i]["stratum"]])
    cards = []
    for n, i in enumerate(draw, 1):
        shutil.copy(d / "screens" / f"{i:03d}.png", out / "img" / f"{i:03d}.png")
        j, s = judged[i], sheet[i]
        e = html.escape
        cards.append(f"""
<section class="card" data-i="{i}">
  <h2>{n}. {e(s['h1'] or '(no title)')}</h2>
  <p class="url"><a href="{e(s['url'])}" target="_blank" rel="noopener">{e(s['url'])}</a></p>
  <div class="row">
    <a href="img/{i:03d}.png" target="_blank"><img src="img/{i:03d}.png" alt="Screenshot of page {i}"></a>
    <div class="read">
      <table>
        <tr><th>Price</th><td>{e(j['price'] or 'blank')}</td></tr>
        <tr><th>Reference price</th><td>{e(j['reference_price'] or 'none')}</td></tr>
        <tr><th>Stock</th><td>{e(j['stock'] or 'blank')}</td></tr>
        <tr><th>Note</th><td>{e(j['note'] or '')}</td></tr>
      </table>
      <fieldset>
        <legend>Is this reading right?</legend>
        <label><input type="radio" name="v{i}" value="agree"> Agree</label>
        <label><input type="radio" name="v{i}" value="price"> Price wrong</label>
        <label><input type="radio" name="v{i}" value="reference"> Reference wrong</label>
        <label><input type="radio" name="v{i}" value="stock"> Stock wrong</label>
        <label><input type="radio" name="v{i}" value="unsure"> Can't tell</label>
      </fieldset>
      <input class="note" type="text" placeholder="Optional note" aria-label="Note for page {n}">
    </div>
  </div>
</section>""")
    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Two Webs | W-A audit check (50 pages)</title>
<style>
body{{font:15px/1.45 system-ui,sans-serif;max-width:1200px;margin:24px auto;padding:0 16px;color:#1b1b1b;background:#fafafa}}
h1{{font-size:22px}} .card{{background:#fff;border:1px solid #ddd;border-radius:8px;padding:14px;margin:14px 0}}
.card h2{{font-size:16px;margin:0 0 4px}} .url{{font-size:12px;margin:0 0 10px;word-break:break-all}}
.row{{display:flex;gap:16px;align-items:flex-start}} img{{width:560px;border:1px solid #ccc}}
.read{{flex:1}} table{{border-collapse:collapse;margin-bottom:10px}} th{{text-align:left;padding:3px 10px 3px 0;color:#555}}
td{{padding:3px 0}} fieldset{{border:1px solid #ddd;border-radius:6px}} label{{display:block;margin:3px 0}}
.note{{width:100%;margin-top:8px;padding:6px}} .bar{{position:sticky;top:0;background:#fafafa;padding:8px 0;border-bottom:1px solid #ddd}}
button{{font:inherit;padding:6px 14px}} #count{{margin-left:10px;color:#555}}
</style></head><body>
<h1>W-A hand audit: your 50-page check</h1>
<p>Each card shows the screenshot of a page reopened on 15 Dec 2026 and what a reviewer read from it. Check the
reading against the screenshot (open it full size by clicking). The price should be what a shopper pays for the
default selection, not a subscription, coupon, bundle, quantity-tier or per-unit amount. The reference price is a
struck, "was", "regular" or "compare at" price. Stock is in, out or unclear. Choices are saved in this browser as
you go; press Export when done and save the CSV in <code>results/WA-audit/review/</code>.</p>
<div class="bar"><button id="export">Export CSV</button><span id="count"></span></div>
{''.join(cards)}
<script>
const KEY='wa-audit-review';
const saved=JSON.parse(localStorage.getItem(KEY)||'{{}}');
const cards=[...document.querySelectorAll('.card')];
function count(){{document.getElementById('count').textContent=Object.values(saved).filter(v=>v.v).length+' of '+cards.length+' checked';}}
cards.forEach(c=>{{const i=c.dataset.i, s=saved[i]||{{}};
  c.querySelectorAll('input[type=radio]').forEach(r=>{{if(r.value===s.v)r.checked=true;
    r.addEventListener('change',()=>{{saved[i]={{...saved[i],v:r.value}};localStorage.setItem(KEY,JSON.stringify(saved));count();}});}});
  const n=c.querySelector('.note'); n.value=s.note||'';
  n.addEventListener('input',()=>{{saved[i]={{...saved[i],note:n.value}};localStorage.setItem(KEY,JSON.stringify(saved));}});}});
count();
document.getElementById('export').onclick=()=>{{
  const q=s=>'"'+String(s||'').replace(/"/g,'""')+'"';
  const rows=['i,verdict,note',...cards.map(c=>{{const s=saved[c.dataset.i]||{{}};return [c.dataset.i,s.v||'',q(s.note)].join(',');}})];
  const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([rows.join('\\n')],{{type:'text/csv'}}));
  a.download='user-check.csv';a.click();}};
</script></body></html>"""
    (out / "index.html").write_text(page)
    print(len(draw), "pages ->", out / "index.html", {s: per[s] for s in strata})


if __name__ == "__main__":
    main()
