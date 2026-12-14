#!/usr/bin/env python3
"""Two Webs channel comparison for one wave: per-page verdicts on price, reference ("was") price, stock and
Shopify JSON, plus agent-UA vs default-UA differences. Price verdicts reuse Black Friday Price Truth's rules
(study/summarise.py) so the two series stay comparable.

Usage: python study/compare.py results/PILOT/wave-*.jsonl --csv results/PILOT/pages.csv > results/PILOT/summary.md
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter

from summarise import AGREE, MEASURED, same, verdict, view_ok

IN_STOCK = {"InStock", "LimitedAvailability", "OnlineOnly", "PreOrder", "PreSale", "BackOrder", "InStoreOnly"}
OUT_STOCK = {"OutOfStock", "SoldOut", "Discontinued"}


FAR_MIN_FONT = 20  # a price far from the product title counts only if it is drawn large


def trust_shown(rec: dict) -> dict:
    """Drop a shown price read far from the product title in small type (related items, tier tables)."""
    for arm in ("plain", "agent"):
        pg = (rec.get(arm) or {}).get("page") or {}
        sh = pg.get("shown")
        if sh and sh.get("near") == 0 and (pg.get("h1") or "").strip() and (sh.get("font") or 0) < FAR_MIN_FONT:
            pg["shown"] = None
            pg["dropped_far_small"] = True
    return rec


def was_verdict(rec: dict) -> str | None:
    """Does the machine channel carry the reference price the shopper sees struck through?"""
    plain = rec.get("plain") or {}
    if not view_ok(plain) or not (plain.get("page") or {}).get("shown"):
        return None
    shown_was = (plain.get("page") or {}).get("was") or []
    mk = (rec.get("raw") or {}).get("markup") or plain.get("markup") or {}
    strike = mk.get("strike") or []
    if not shown_was:
        return "no_sale_shown" if not strike else "markup_only_strike"
    if any(abs(s - w) < 0.005 for s in strike for w in shown_was):
        return "sale_marked"
    return "sale_unmarked"


def stock_verdict(rec: dict) -> str | None:
    plain = rec.get("plain") or {}
    if not view_ok(plain):
        return None
    page = plain.get("page") or {}
    mk = (rec.get("raw") or {}).get("markup") or plain.get("markup") or {}
    av = mk.get("availability") or []
    if not av:
        return "no_markup_stock"
    # With variants the page shows one selection, so only an all-in or all-out markup is compared.
    all_in = all(a in IN_STOCK for a in av)
    all_out = all(a in OUT_STOCK for a in av)
    shown_out = bool(page.get("unavailable_text")) or (bool(page.get("sold_out_text")) and page.get("cart_enabled") is not True)
    shown_in = page.get("cart_enabled") is True and not page.get("sold_out_text")
    if all_in and shown_out:
        return "markup_in_page_out"
    if all_out and shown_in:
        return "markup_out_page_in"
    if not (all_in or all_out):
        return "variants_mixed"
    # Rule 5: no readable shown stock (no cart control, no sold-out wording) is not measured, not agreement.
    if (all_in and shown_in) or (all_out and shown_out):
        return "agree"
    return "unclear"


def json_verdict(rec: dict) -> str | None:
    j = rec.get("json") or {}
    shown = ((rec.get("plain") or {}).get("page") or {}).get("shown")
    if j.get("price") is None or not shown:
        return None
    if same(shown, j["price"]) or any(same(shown, v) for v in j.get("variant_prices") or []):
        return "match"  # .js "price" is the lowest variant; the page shows the selected one
    return "json_higher" if j["price"] > shown["value"] else "json_lower"


def agent_diff(rec: dict) -> str | None:
    a, p = rec.get("agent") or {}, rec.get("plain") or {}
    if not (a or p):
        return None
    if bool(a.get("walled")) != bool(p.get("walled")):
        return "walled_" + ("agent_only" if a.get("walled") else "plain_only")
    if not (view_ok(a) and view_ok(p)):
        return None
    sa, sp = (a.get("page") or {}).get("shown"), (p.get("page") or {}).get("shown")
    if sa and sp and abs(sa["value"] - sp["value"]) >= 0.005:
        return "shown_price_differs"
    ma, mp = (a.get("markup") or {}).get("headline"), (p.get("markup") or {}).get("headline")
    if ma is not None and mp is not None and abs(ma - mp) >= 0.005:
        return "markup_price_differs"
    return "same"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--csv")
    a = ap.parse_args()
    rows = []
    for f in a.files:
        for line in open(f):
            if not line.strip():
                continue
            rec = trust_shown(json.loads(line))
            v = verdict(rec)
            rows.append({"site": rec.get("site"), "platform": rec.get("platform"), "url": rec.get("url"),
                         "price": v["verdict"], "markup": v.get("markup"), "shown": v.get("shown"), "diff": v.get("diff"),
                         "was": was_verdict(rec), "stock": stock_verdict(rec), "json": json_verdict(rec),
                         "agent_vs_plain": agent_diff(rec)})
    if a.csv:
        with open(a.csv, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
    print(f"# Two Webs comparison\n\n{len(rows)} pages on {len({r['site'] for r in rows})} sites.\n")
    for field in ("price", "was", "stock", "json", "agent_vs_plain"):
        c = Counter(r[field] for r in rows if r[field] is not None)
        print(f"## {field}\n\n| verdict | pages |\n|---|---:|")
        for k, n in c.most_common():
            print(f"| {k} | {n} |")
        print()
    measured = [r for r in rows if r["price"] in MEASURED]
    off = [r for r in measured if r["price"] not in AGREE]
    print(f"Price measured on {len(measured)} pages; machine and human channel disagree on {len(off)} "
          f"(flagged by rule, before hand audit).\n")
    by_p = Counter(r["platform"] for r in measured)
    off_p = Counter(r["platform"] for r in off)
    print("| platform | measured | disagree |\n|---|---:|---:|")
    for p, n in by_p.most_common():
        print(f"| {p} | {n} | {off_p.get(p, 0)} |")


if __name__ == "__main__":
    main()
