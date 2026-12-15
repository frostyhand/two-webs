#!/usr/bin/env python3
"""Build blind judging cards for the W-A hand audit: the reopened page's visible text (handcheck.jsonl), cut to a
window around the product title, plus its screenshot path. Cards carry no stratum, flag or W-A reading, so the
reviewer only reports what the page shows; analysis/audit_score.py compares that with the markup.

Usage: python analysis/audit_cards.py results/WA-audit --batch 100   -> results/WA-audit/cards/batch-NN.md
"""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

def window(text: str, title: str | None, size: int = 1800) -> str:
    if not text:
        return ""
    start = 0
    if title:
        t = title.strip()[:40].lower()
        low = text.lower()
        first = low.find(t)
        second = low.find(t, first + 1) if first >= 0 else -1
        # The title often appears once in breadcrumbs, then again as the heading; prefer the heading.
        start = second if second >= 0 else max(first, 0)
        start = max(start - 150, 0)
    return text[start:start + size]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--batch", type=int, default=100)
    a = ap.parse_args()
    d = Path(a.dir)
    sheet = [json.loads(line) for line in open(d / "sheet.jsonl") if line.strip()]
    hc = {}
    for line in open(d / "handcheck.jsonl"):
        if line.strip():
            r = json.loads(line)
            hc[r["i"]] = r  # the latest attempt for a page wins
    (d / "cards").mkdir(exist_ok=True)
    # The sample is stored in stratum order; shuffle (study seed) so a batch says nothing about the flags.
    order = sheet[:]
    random.Random(20261205).shuffle(order)
    for b in range(0, len(order), a.batch):
        out = []
        for s in order[b:b + a.batch]:
            h = hc.get(s["i"], {})
            out.append(f"## Page {s['i']:03d} | {s['site']}\n")
            out.append(f"URL: {s['url']}  \nProduct title: {s['h1']}\n")
            if h.get("error") or not h:
                out.append(f"Reopened 15 Dec: FAILED ({h.get('error', 'not fetched')})\n")
            else:
                out.append(f"Reopened 15 Dec: HTTP {h.get('status')}, final URL {h.get('final')}  \n"
                           f"Screenshot: {(d / 'screens' / (format(s['i'], '03d') + '.png')).resolve()}\n")
                out.append("```text\n" + window(h.get("text_top", ""), s["h1"]) + "\n```\n")
        (d / "cards" / f"batch-{b // a.batch:02d}.md").write_text("\n".join(out))
    print(len(sheet), "cards,", len(hc), "fetched")


if __name__ == "__main__":
    main()
