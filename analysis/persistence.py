#!/usr/bin/env python3
"""Persistence of W-A flags in a later wave (RQ3, PROTOCOL.md "Outcomes and analysis plan").

Reads the per-page outcome CSVs that primary.py writes (--pages) for W-A and a later wave (W-B or W-C),
joins them on URL (the fixed panel, 4a) and reports, for each of P1 to P3:

- W-A flags, and what each became in the later wave: still flagged, now agreeing, page gone (404/410),
  not measured for another reason, or not in the later wave's files at all;
- persistence = still flagged / (still flagged + now agreeing), with Wilson 95% at page level and a
  site-level cluster bootstrap (2,000 resamples, seed 20261205);
- new flags: pages measured without a flag in W-A and flagged in the later wave;
- for P2, whether a persisting flag kept the same sign and dollar difference.

Flags are rule flags, not audited findings, in both waves (the rules are frozen, PROTOCOL.md decisions
of 19 Dec 2026), so persistence is reported raw.

Usage: python analysis/persistence.py results/WA-pages.csv results/WB-pages.csv --label W-B > results/WB-persistence.md
"""
from __future__ import annotations

import argparse
import csv
import math
from collections import Counter, defaultdict

import numpy as np

SEED = 20261205
RESAMPLES = 2000
Z = 1.959964
OUTCOMES = ("P1", "P2", "P3")


def load(path: str) -> dict[str, dict]:
    with open(path, newline="") as fh:
        return {r["url"]: r for r in csv.DictReader(fh)}


def state(v: str | None) -> str:
    """Map a cell of a pages CSV to flag / agree / gone / not_measured / missing."""
    if v is None:
        return "missing"
    if v == "1":
        return "flag"
    if v == "0":
        return "agree"
    if v == "gone":
        return "gone"
    return "not_measured"


def page_gone(r: dict | None) -> bool:
    return r is not None and any(r.get(o) == "gone" for o in OUTCOMES)


def wilson(k: int, n: int) -> tuple[float, float]:
    if n == 0:
        return (math.nan, math.nan)
    p = k / n
    d = 1 + Z * Z / n
    c = (p + Z * Z / (2 * n)) / d
    h = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / d
    return (c - h, c + h)


def cluster_boot(by_site: dict[str, list[int]], rng: np.random.Generator) -> tuple[float, float]:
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
    ap.add_argument("wave_a", help="W-A pages CSV from primary.py --pages")
    ap.add_argument("later", help="later wave pages CSV from primary.py --pages")
    ap.add_argument("--label", default="later wave")
    a = ap.parse_args()

    A, L = load(a.wave_a), load(a.later)
    rng = np.random.default_rng(SEED)
    matched = sum(1 for u in A if u in L)
    gone = sum(1 for u in A if page_gone(L.get(u)))
    extra = sum(1 for u in L if u not in A)

    print(f"# Two Webs persistence: W-A to {a.label}\n")
    print(f"W-A panel {len(A)} pages; {matched} found in the {a.label} files, {len(A) - matched} missing, "
          f"{gone} gone (404/410). {extra} {a.label} URLs are not in the W-A panel and are ignored. "
          "Flags are frozen-rule flags, not audited findings.\n")
    print("| Outcome | W-A flags | Still flagged | Now agree | Gone | Not measured | Missing | Persistence | "
          "Wilson 95% | Site bootstrap 95% | New flags |\n|---|---:|---:|---:|---:|---:|---:|---:|---|---|---:|")

    p2_same, p2_changed = 0, Counter()
    for o in OUTCOMES:
        moves = Counter()
        by_site = defaultdict(list)
        new_flags = 0
        for u, ra in A.items():
            rl = L.get(u)
            sa = state(ra.get(o))
            sl = "gone" if page_gone(rl) else state(rl.get(o) if rl else None)
            if sa == "agree" and sl == "flag":
                new_flags += 1
            if sa != "flag":
                continue
            moves[sl] += 1
            if sl in ("flag", "agree"):
                by_site[ra["site"]].append(1 if sl == "flag" else 0)
            if o == "P2" and sl == "flag":
                da, dl = ra.get("P2_shopper_minus_markup") or "", rl.get("P2_shopper_minus_markup") or ""
                if da == dl:
                    p2_same += 1
                else:
                    try:
                        sign = "same sign" if (float(da) > 0) == (float(dl) > 0) else "sign flipped"
                    except ValueError:
                        sign = "difference unknown"
                    p2_changed[sign] += 1
        k, n = moves["flag"], moves["flag"] + moves["agree"]
        wl, wh = wilson(k, n)
        bl, bh = cluster_boot(by_site, rng)
        total = sum(moves.values())
        print(f"| {o} | {total} | {moves['flag']} | {moves['agree']} | {moves['gone']} | "
              f"{moves['not_measured']} | {moves['missing']} | {pct(k / n if n else math.nan)} | "
              f"{pct(wl)} to {pct(wh)} | {pct(bl)} to {pct(bh)} | {new_flags} |")

    still = p2_same + sum(p2_changed.values())
    if still:
        parts = ", ".join(f"{v} {k}" for k, v in sorted(p2_changed.items()))
        print(f"\nP2 flags that persist: {p2_same} of {still} keep the same signed dollar difference"
              + (f"; the rest changed ({parts})." if parts else "."))


if __name__ == "__main__":
    main()
