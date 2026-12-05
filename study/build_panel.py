#!/usr/bin/env python3
"""Discovery output (study/discover.py jsonl) -> page panel csv for study/wave.py.

A page enters the panel if it was fetched with status 200 and carries Product markup or og:type product.
US paths only (pages under another country's or language's path are dropped).
"""
from __future__ import annotations

import csv
import json
import re
import sys
from urllib.parse import urlparse

FOREIGN = re.compile(r"^/(?!us/|en-us/)(?:[a-z]{2}(?:[-_][a-z]{2})?)/", re.I)


def main(src: list[str], out: str):
    rows = []
    for path in src:
        for line in open(path):
            rec = json.loads(line)
            site = urlparse(rec.get("origin_used") or rec["origin"]).hostname
            platform_panel = rec.get("panel", "")
            for p in rec.get("pages") or []:
                if not (p.get("product") or p.get("og_product")):
                    continue
                if FOREIGN.match(urlparse(p["url"]).path):
                    continue
                rows.append({"site": site, "panel": platform_panel, "platform": platform_panel.split("|")[1] if "|" in platform_panel else "",
                             "url": p["url"], "markup_price": int(bool(p.get("price")))})
    seen, uniq = set(), []
    for r in rows:
        if r["url"] not in seen:
            seen.add(r["url"])
            uniq.append(r)
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["site", "panel", "platform", "url", "markup_price"])
        w.writeheader()
        w.writerows(uniq)
    print(f"{len(uniq)} pages on {len({r['site'] for r in uniq})} sites -> {out}", file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1:-1], sys.argv[-1])
