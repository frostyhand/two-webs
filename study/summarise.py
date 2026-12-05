#!/usr/bin/env python3
"""Verdicts for one or more waves (see PROTOCOL.md), as a Markdown summary plus a per-page CSV.

Usage: python study/summarise.py results/W0.jsonl [more.jsonl ...] --csv results/W0-pages.csv > results/W0-summary.md
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from datetime import date

MEASURED = ("match", "match_rounded", "match_variant", "markup_higher", "markup_lower")
AGREE = ("match", "match_rounded", "match_variant")


def same(shown: dict, m: float) -> bool:
    if abs(shown["value"] - m) < 0.005:
        return True
    # cents drawn as a superscript read as "$4999"; a shown "$49" against 49.00
    digits = f"{m:.2f}".replace(".", "")
    if shown["digits"] == digits:
        return True
    return not shown["cents_shown"] and abs(shown["value"] - round(m)) < 0.005 and abs(m - round(m)) < 0.005


def view_ok(v: dict | None) -> bool:
    return bool(v) and not v.get("walled") and not v.get("error") and (v.get("status") or 0) < 400


def verdict(rec: dict) -> dict:
    out = {"verdict": None, "markup_source": None, "markup": None, "shown": None}
    if rec.get("robots_disallow"):
        out["verdict"] = "robots_disallow"
        return out
    if rec.get("error") and not rec.get("raw"):
        out["verdict"] = "error"
        return out
    raw, plain, agent = rec.get("raw") or {}, rec.get("plain") or {}, rec.get("agent") or {}
    if plain.get("status") in (404, 410) or raw.get("status") in (404, 410):
        out["verdict"] = "gone"
        return out
    if plain.get("walled") or (not view_ok(plain) and raw.get("walled")):
        out["verdict"] = "walled"
        return out
    if not view_ok(plain):
        out["verdict"] = "error"
        return out
    rm, pm = raw.get("markup") or {}, plain.get("markup") or {}
    if rm.get("headline") is not None:
        mk, src = rm, "raw"
    elif pm.get("headline") is not None:
        mk, src = pm, "rendered"
    else:
        out["verdict"] = "no_markup_price"
        return out
    out.update(markup_source=src, markup=mk["headline"])
    if mk.get("currencies") and "USD" not in mk["currencies"]:
        out["verdict"] = "non_usd"
        return out
    shown = (plain.get("page") or {}).get("shown")
    if not shown:
        out["verdict"] = "no_shown_price"
        return out
    out["shown"] = shown["value"]
    out["diff"] = round(mk["headline"] - shown["value"], 2)
    out["diff_pct"] = round(100 * out["diff"] / shown["value"], 1) if shown["value"] else None
    if same(shown, mk["headline"]):
        out["verdict"] = "match"
    elif not shown["cents_shown"] and abs(out["diff"]) < 1:
        out["verdict"] = "match_rounded"  # page shows whole dollars ("$18" for 17.87)
    elif any(same(shown, p) for p in mk.get("all", [])) or any(same(shown, p) for p in pm.get("all", [])):
        out["verdict"] = "match_variant"
    elif mk["headline"] > shown["value"]:
        out["verdict"] = "markup_higher"
    else:
        out["verdict"] = "markup_lower"
    return out


def extras(rec: dict, wave_day: date | None) -> dict:
    raw, plain, agent = rec.get("raw") or {}, rec.get("plain") or {}, rec.get("agent") or {}
    rm, pm = raw.get("markup") or {}, plain.get("markup") or {}
    page = plain.get("page") or {}
    shown = page.get("shown")
    e = {}
    if rm.get("headline") is not None and pm.get("headline") is not None:
        e["raw_vs_rendered_differ"] = abs(rm["headline"] - pm["headline"]) >= 0.005
    if shown:
        e["sale_shown"] = any(w > shown["value"] + 0.005 for w in page.get("was", []))
        mk = rm if rm.get("headline") is not None else pm
        e["sale_in_markup"] = bool(mk.get("strike"))
    # agent treatment: same browser, agent declared or not
    if (agent or plain) and not rec.get("robots_disallow"):
        a_ok, p_ok = view_ok(agent), view_ok(plain)
        e["agent_access_differs"] = a_ok != p_ok
        e["agent_blocked_only"] = p_ok and not a_ok
        a_s = ((agent.get("page") or {}).get("shown") or {}).get("value") if a_ok else None
        p_s = shown["value"] if (p_ok and shown) else None
        if a_s is not None and p_s is not None:
            e["agent_price_differs"] = abs(a_s - p_s) >= 0.005
    if wave_day:
        vu = (rm.get("valid_until") or []) + (pm.get("valid_until") or [])
        past = []
        for v in vu:
            try:
                past.append(date.fromisoformat(v[:10]) < wave_day)
            except ValueError:
                pass
        if past:
            e["valid_until_passed"] = all(past)
    return e


def pct(a, b):
    return f"{100 * a / b:.0f}%" if b else "n/a"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--csv")
    a = ap.parse_args()
    recs = [json.loads(l) for f in a.files for l in open(f) if l.strip()]
    rows = []
    for r in recs:
        day = date.fromisoformat(r["ts"][:10]) if r.get("ts") else None
        v = verdict(r)
        e = extras(r, day)
        shown = ((r.get("plain") or {}).get("page") or {}).get("shown") or {}
        rows.append({"wave": r["wave"], "site": r["site"], "panel": r["panel"], "url": r["url"], **v, **e,
                     "shown_text": shown.get("text"), "h1": ((r.get("plain") or {}).get("page") or {}).get("h1")})

    print(f"# Black Friday Price Truth: {', '.join(sorted({r['wave'] for r in rows}))}\n")
    for wave in sorted({r["wave"] for r in rows}):
        for panel in ("named", "named_topup", "top10k", None):
            sub = [r for r in rows if r["wave"] == wave and (panel is None or r["panel"] == panel)]
            if not sub:
                continue
            label = {"named": "named US retailers", "named_topup": "named US retailers added before W0", "top10k": "US top-10k shops", None: "all"}[panel]
            c = Counter(r["verdict"] for r in sub)
            meas = [r for r in sub if r["verdict"] in MEASURED]
            print(f"## {wave}, {label}\n")
            print(f"Pages in panel: {len(sub)}, sites: {len({r['site'] for r in sub})}. Pages measured (markup price and shown price both read): {len(meas)}.\n")
            print("| Verdict | Pages | Share of measured |\n|---|---:|---:|")
            for k in MEASURED:
                print(f"| {k} | {c[k]} | {pct(c[k], len(meas))} |")
            for k in ("no_markup_price", "no_shown_price", "non_usd", "walled", "gone", "robots_disallow", "error"):
                if c[k]:
                    print(f"| {k} | {c[k]} | |")
            mism = [r for r in meas if r["verdict"].startswith("markup_")]
            site_meas = {r["site"] for r in meas}
            site_mism = {r["site"] for r in mism}
            big = [r for r in mism if abs(r.get("diff_pct") or 0) >= 1 and abs(r.get("diff") or 0) >= 1]
            print(f"\nMismatches of at least $1 and 1%: {len(big)} (markup higher: {sum(r['diff'] > 0 for r in big)}, lower: {sum(r['diff'] < 0 for r in big)}).")
            print(f"\nSites with at least one measured page: {len(site_meas)}; with at least one mismatch: {len(site_mism)} ({pct(len(site_mism), len(site_meas))}).\n")
            sale = [r for r in meas if r.get("sale_shown")]
            sale_ok = [r for r in sale if r["verdict"] in AGREE]
            print(f"Pages showing a sale (a struck \"was\" price): {len(sale)}; markup carries the sale price: {len(sale_ok)} ({pct(len(sale_ok), len(sale))}); markup also marks the old price: {sum(1 for r in sale if r.get('sale_in_markup'))}.\n")
            rv = [r for r in sub if "raw_vs_rendered_differ" in r]
            print(f"Raw and rendered markup both priced: {len(rv)}; they differ: {sum(r['raw_vs_rendered_differ'] for r in rv)} ({pct(sum(r['raw_vs_rendered_differ'] for r in rv), len(rv))}).\n")
            at = [r for r in sub if "agent_access_differs" in r]
            ap_ = [r for r in sub if "agent_price_differs" in r]
            print(f"Agent declared vs not: access differs on {sum(r['agent_access_differs'] for r in at)} of {len(at)} pages (agent-only blocks: {sum(r['agent_blocked_only'] for r in at)}); shown price differs on {sum(r['agent_price_differs'] for r in ap_)} of {len(ap_)}.\n")
            vu = [r for r in sub if r.get("valid_until_passed")]
            if vu:
                print(f"Pages whose every `priceValidUntil` has passed: {len(vu)}.\n")
    if a.csv:
        keys = list(dict.fromkeys(k for r in rows for k in r))
        with open(a.csv, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=keys)
            w.writeheader()
            w.writerows(rows)
        print(f"per-page verdicts -> {a.csv}", file=sys.stderr)


if __name__ == "__main__":
    main()
