#!/usr/bin/env python3
"""Primary outcomes P1 to P3 for one wave (PROTOCOL.md, "Outcomes and analysis plan").

P1  sale pages (struck reference price shown near the title) whose markup carries no reference price
P2  pages whose markup price differs from the shown price, with the signed dollar difference
P3  pages whose markup availability differs from the shown availability

Each rate: flagged / measured, `not_measured` counted and kept out of the denominator; Wilson 95% at page
level; site-level cluster bootstrap (2,000 resamples, seed 20261205); platforms with at least 30 measured
pages; audit-corrected rate (raw x audited precision) when --precision is given. Rule flags are not
findings until audited.

Usage: python analysis/primary.py $(cat results/WA-files.txt) --pages results/WA-pages.csv \
           [--precision P1=0.95 --precision P2=0.80 --precision P3=0.70] > results/WA-primary.md
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "study"))
from compare import stock_verdict, trust_shown, was_verdict  # noqa: E402
from summarise import AGREE, MEASURED, verdict  # noqa: E402

SEED = 20261205
RESAMPLES = 2000
MIN_PLATFORM = 30
Z = 1.959964


def outcomes(rec: dict) -> dict:
    """Per page: for each outcome, 1 (flag), 0 (measured, no flag) or a not-measured reason."""
    rec = trust_shown(rec)
    v = verdict(rec)
    out = {"site": rec.get("site"), "platform": rec.get("platform") or "", "url": rec.get("url")}

    w = was_verdict(rec)
    mk = (rec.get("raw") or {}).get("markup") or (rec.get("plain") or {}).get("markup") or {}
    if w in ("sale_marked", "sale_unmarked"):
        # P1 asks whether markup carries any reference price; a struck price that does not match is reported apart.
        out["P1"] = 0 if mk.get("strike") else 1
        out["P1_note"] = "reference_differs" if (w == "sale_unmarked" and mk.get("strike")) else ""
    else:
        out["P1"] = w or "not_measured"

    if v["verdict"] in MEASURED:
        out["P2"] = 0 if v["verdict"] in AGREE else 1
        # signed from the shopper's side: what the shopper is asked to pay minus what the markup told the agent
        out["P2_shopper_minus_markup"] = round(-v["diff"], 2) if out["P2"] == 1 and v.get("diff") is not None else ""
    else:
        out["P2"] = v["verdict"] or "not_measured"

    s = stock_verdict(rec)
    if s in ("markup_in_page_out", "markup_out_page_in"):
        out["P3"], out["P3_note"] = 1, s
    elif s == "agree":
        out["P3"], out["P3_note"] = 0, ""
    else:
        out["P3"], out["P3_note"] = s or "not_measured", ""
    return out


def wilson(k: int, n: int) -> tuple[float, float]:
    if n == 0:
        return (math.nan, math.nan)
    p = k / n
    d = 1 + Z * Z / n
    c = (p + Z * Z / (2 * n)) / d
    h = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / d
    return (c - h, c + h)


def cluster_boot(by_site: dict[str, list[int]], rng: np.random.Generator) -> tuple[float, float]:
    """Percentile interval of flagged/measured when whole sites are resampled with replacement."""
    k = np.array([sum(v) for v in by_site.values()], dtype=float)
    n = np.array([len(v) for v in by_site.values()], dtype=float)
    if len(n) == 0:
        return (math.nan, math.nan)
    idx = rng.integers(0, len(n), size=(RESAMPLES, len(n)))
    rates = k[idx].sum(axis=1) / n[idx].sum(axis=1)
    lo, hi = np.percentile(rates, [2.5, 97.5])
    return (float(lo), float(hi))


def pct(x: float) -> str:
    return "n/a" if math.isnan(x) else f"{100 * x:.1f}%"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--pages", help="per-page outcome CSV")
    ap.add_argument("--precision", action="append", default=[], help="audited precision, e.g. P2=0.81")
    a = ap.parse_args()
    precision = {k: float(v) for k, v in (p.split("=", 1) for p in a.precision)}

    # A page reached from two shops (e.g. subdomains redirecting to one product) counts once,
    # keeping the first in file order, the same rule merge_panel.py applies to the panel.
    rows, seen, dupes = [], set(), 0
    for f in a.files:
        for line in open(f):
            if line.strip():
                rec = json.loads(line)
                if rec.get("url") in seen:
                    dupes += 1
                    continue
                seen.add(rec.get("url"))
                rows.append(outcomes(rec))
    if a.pages:
        cols = ["site", "platform", "url", "P1", "P1_note", "P2", "P2_shopper_minus_markup", "P3", "P3_note"]
        with open(a.pages, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)

    rng = np.random.default_rng(SEED)
    print(f"# Two Webs primary outcomes\n\n{len(rows)} pages on {len({r['site'] for r in rows})} sites, "
          f"{len(a.files)} wave files ({dupes} repeat URLs dropped). Rates are rule flags before the hand audit "
          "unless marked corrected.\n")
    print("| Outcome | Flagged | Measured | Rate | Wilson 95% | Site bootstrap 95% | Corrected |\n|---|---:|---:|---:|---|---|---:|")
    detail = {}
    for o in ("P1", "P2", "P3"):
        meas = [r for r in rows if r[o] in (0, 1)]
        k = sum(r[o] for r in meas)
        n = len(meas)
        by_site = defaultdict(list)
        for r in meas:
            by_site[r["site"]].append(r[o])
        wl, wh = wilson(k, n)
        bl, bh = cluster_boot(by_site, rng)
        rate = k / n if n else math.nan
        corr = pct(rate * precision[o]) if o in precision else ""
        print(f"| {o} | {k} | {n} | {pct(rate)} | {pct(wl)} to {pct(wh)} | {pct(bl)} to {pct(bh)} | {corr} |")
        detail[o] = (meas, Counter(r[o] for r in rows if r[o] not in (0, 1)))

    for o in ("P1", "P2", "P3"):
        meas, nm = detail[o]
        print(f"\n## {o}\n\nNot in the denominator: " + (", ".join(f"{k} {v}" for k, v in nm.most_common()) or "none") + ".")
        if o == "P1":
            rd = sum(1 for r in meas if r.get("P1_note") == "reference_differs")
            print(f"\nSale pages whose markup carries a different reference price (not counted as P1): {rd}.")
        if o == "P2":
            d = np.array([r["P2_shopper_minus_markup"] for r in meas if r["P2"] == 1 and r["P2_shopper_minus_markup"] != ""], dtype=float)
            if len(d):
                q = np.percentile(d, [25, 50, 75])
                print(f"\nSigned difference, shopper price minus markup price, on {len(d)} flagged pages: "
                      f"median ${q[1]:.2f} (IQR ${q[0]:.2f} to ${q[2]:.2f}); shopper asked for more on {int((d > 0).sum())}, "
                      f"less on {int((d < 0).sum())}.")
        if o == "P3":
            c = Counter(r.get("P3_note") for r in meas if r["P3"] == 1)
            print("\nDirection: " + (", ".join(f"{k} {v}" for k, v in c.most_common()) or "none") + ".")
        by_p = defaultdict(list)
        for r in meas:
            by_p[r["platform"] or "unknown"].append(r)
        big = sorted(((p, rs) for p, rs in by_p.items() if len(rs) >= MIN_PLATFORM), key=lambda x: -len(x[1]))
        if big:
            print("\n| Platform | Flagged | Measured | Rate | Wilson 95% |\n|---|---:|---:|---:|---|")
            for p, rs in big:
                k = sum(r[o] for r in rs)
                wl, wh = wilson(k, len(rs))
                print(f"| {p} | {k} | {len(rs)} | {pct(k / len(rs))} | {pct(wl)} to {pct(wh)} |")
        small = sum(len(rs) for p, rs in by_p.items() if len(rs) < MIN_PLATFORM)
        print(f"\nPlatforms under {MIN_PLATFORM} measured pages (not reported): {small} pages.")


if __name__ == "__main__":
    main()
