#!/usr/bin/env python3
"""Score the W-A hand audit. Reviewers judged blind cards (analysis/audit_cards.py) and reported, per page, what
the shopper sees: price for the default selection, reference ("was") price, stock. This script compares those with
the markup W-A recorded (sheet.jsonl) and with W-A's own shopper reading, then reports precision and recall.

Judged CSV columns: i, readable (yes/no), reason, price, reference_price, stock (in/out/unclear), note

Truth per page, for the page's stratum outcome:
  P1: 1 if the page shows a reference price above the price and no markup strike equals it; 0 if no reference price
      or the markup carries it.
  P2: 1 if the price differs from the markup headline price by a cent or more; 0 if equal.
  P3: 1 if shown stock is out while the markup is all in stock, or in while all out; 0 if they agree; stock
      "unclear" is not judged.
A page now showing a price unlike both W-A's reading and the markup (P2), or a flagged sale that has ended with the
price moved (P1), is labelled "changed" and kept out of precision and recall.

Usage: python analysis/audit_score.py results/WA-audit --pages results/WA-pages.csv > results/WA-audit/AUDIT.md
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import Counter, defaultdict
from pathlib import Path


def num(x: str | None) -> float | None:
    try:
        return float(str(x).replace("$", "").replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def eq(a: float | None, b: float | None) -> bool:
    return a is not None and b is not None and abs(a - b) < 0.005


def wilson(k: int, n: int) -> str:
    if not n:
        return "n/a"
    z, p = 1.96, k / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return f"{100 * (c - h):.1f}% to {100 * (c + h):.1f}%"


def truth(s: dict, j: dict) -> str:
    if (j.get("readable") or "").strip().lower() != "yes":
        return "unreadable"
    out = s["stratum"].split("_")[0]
    price, ref = num(j.get("price")), num(j.get("reference_price"))
    m = s["markup_price"]
    if out == "P1":
        if price is None:
            return "unreadable"
        if ref is None or ref <= price:
            if s["shown_was"] and not eq(price, s["shown_price"]):
                return "changed"
            return "0"
        return "0" if any(eq(ref, x) for x in s["markup_strike"]) else "1"
    if out == "P2":
        if price is None or m is None:
            return "unreadable"
        if eq(price, m):
            return "0"
        if s["shown_price"] is not None and not eq(price, s["shown_price"]):
            return "changed"
        return "1"
    stock = (j.get("stock") or "").strip().lower()
    av = s["markup_availability"]
    all_in = bool(av) and all(a not in ("OutOfStock", "SoldOut", "Discontinued") for a in av)
    if stock not in ("in", "out"):
        return "unreadable"
    return "1" if (stock == "out") == all_in else "0"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--pages", required=True, help="per-page outcome CSV of the whole panel (for stratum sizes)")
    a = ap.parse_args()
    d = Path(a.dir)
    sheet = {json.loads(x)["i"]: json.loads(x) for x in open(d / "sheet.jsonl") if x.strip()}
    judged = {}
    for f in sorted((d / "judged").glob("*.csv")):
        for r in csv.DictReader(open(f)):
            judged[int(r["i"])] = r
    rows = []
    for i, s in sorted(sheet.items()):
        t = truth(s, judged[i]) if i in judged else "not_judged"
        rows.append({**{k: s[k] for k in ("i", "stratum", "site", "url")}, "truth": t,
                     "note": (judged.get(i) or {}).get("note", "")})
    with open(d / "scored.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    by = defaultdict(Counter)
    for r in rows:
        by[r["stratum"]][r["truth"]] += 1
    panel = Counter()
    for r in csv.DictReader(open(a.pages)):
        for o in ("P1", "P2", "P3"):
            if r[o] in ("0", "1"):
                panel[(o, r[o])] += 1

    print("# W-A hand audit\n")
    print(f"{len(rows)} sampled pages, {len(judged)} judged from blind cards. Truth compares what the reviewer read "
          "on the reopened page (15 Dec) with the markup W-A recorded (14 Dec).\n")
    print("| Stratum | True (1) | False (0) | Changed | Unreadable | Not judged |")
    print("|---|---:|---:|---:|---:|---:|")
    for st in sorted(by):
        c = by[st]
        print(f"| {st} | {c['1']} | {c['0']} | {c['changed']} | {c['unreadable']} | {c['not_judged']} |")
    print("\n| Outcome | Precision | Wilson 95% | Missed in unflagged | Recall (weighted) | Raw rate | Corrected |")
    print("|---|---:|---|---:|---:|---:|---:|")
    for o in ("P1", "P2", "P3"):
        f, u = by[f"{o}_flagged"], by[f"{o}_unflagged"]
        tp, fp = f["1"], f["0"]
        miss, ok = u["1"], u["0"]
        prec = tp / (tp + fp) if tp + fp else float("nan")
        miss_rate = miss / (miss + ok) if miss + ok else float("nan")
        nf, nu = panel[(o, "1")], panel[(o, "0")]
        est_tp, est_fn = prec * nf, miss_rate * nu
        recall = est_tp / (est_tp + est_fn) if est_tp + est_fn else float("nan")
        raw = nf / (nf + nu) if nf + nu else float("nan")
        print(f"| {o} | {100 * prec:.1f}% ({tp}/{tp + fp}) | {wilson(tp, tp + fp)} | {miss}/{miss + ok} | "
              f"{100 * recall:.1f}% | {100 * raw:.1f}% | {100 * raw * prec:.1f}% |")
    print("\nRecall weights the unflagged miss rate by the panel's unflagged count and precision by its flagged count. "
          "Corrected = raw rate x precision (protocol). Changed and unreadable pages are left out.")


if __name__ == "__main__":
    main()
