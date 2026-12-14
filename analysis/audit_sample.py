#!/usr/bin/env python3
"""Draw the hand-audit sample (PROTOCOL.md, "Ground truth"): about 400 flagged and 200 unflagged pages.

Flagged pages are split evenly across P1, P2 and P3 (precision per outcome); unflagged pages are split evenly
across pages measured with no flag on P1, P2 and P3 (recall per outcome). At most one page per site in each
stratum, and no page in two strata. Seeded, so the same pages CSV always gives the same sample.

Usage: python analysis/audit_sample.py results/WA-pages.csv --out results/WA-audit/sample.csv
       (also writes urls.txt next to it for study/handcheck.py)
"""
from __future__ import annotations

import argparse
import csv
import random
from pathlib import Path

SEED = 20261205


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pages")
    ap.add_argument("--out", default="results/WA-audit/sample.csv")
    ap.add_argument("--flagged", type=int, default=400)
    ap.add_argument("--unflagged", type=int, default=200)
    a = ap.parse_args()

    rows = list(csv.DictReader(open(a.pages)))
    rng = random.Random(SEED)
    rng.shuffle(rows)
    flag = lambda r, o: r[o] == "1"  # noqa: E731
    clean = lambda r: all(r[o] != "1" for o in ("P1", "P2", "P3"))  # noqa: E731

    strata = []
    for o in ("P1", "P2", "P3"):
        strata.append((f"{o}_flagged", lambda r, o=o: flag(r, o), a.flagged // 3 + (1 if o == "P1" and a.flagged % 3 else 0)))
    for o in ("P1", "P2", "P3"):
        strata.append((f"{o}_unflagged", lambda r, o=o: r[o] == "0" and clean(r), a.unflagged // 3 + (a.unflagged % 3 if o == "P1" else 0)))

    used, out = set(), []
    for name, pick, want in strata:
        sites, got = set(), 0
        for r in rows:
            if got >= want:
                break
            if r["url"] in used or r["site"] in sites or not pick(r):
                continue
            used.add(r["url"])
            sites.add(r["site"])
            out.append({"stratum": name, **r})
            got += 1
        print(f"{name}: {got} of {want}")

    path = Path(a.out)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["stratum"] + list(rows[0].keys()))
        w.writeheader()
        w.writerows(out)
    (path.parent / "urls.txt").write_text("\n".join(r["url"] for r in out) + "\n")
    print(f"{len(out)} pages -> {path} (+ urls.txt)")


if __name__ == "__main__":
    main()
