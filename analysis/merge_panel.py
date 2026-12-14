#!/usr/bin/env python3
"""Build the fixed W-A page panel (PROTOCOL.md 4a and deviation 1).

Keeps the shards whose runner was on the required network (vantage file), drops every other shard,
and writes the merged page list for W-B and W-C plus the list of W-A wave files that go with it.
Stops if a shop shows up in two kept shards or if any shop of the frame has no kept shard.

Usage: python analysis/merge_panel.py results/WA1 results/WA2 results/WA3 \
           --frame data/frame.csv --out data/panel-WA.csv --files results/WA-files.txt
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

COLUMNS = ["site", "panel", "platform", "url", "markup_price"]


def network(vantage: Path) -> str:
    return (json.loads(vantage.read_text()).get("network") or "").split(" ")[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dirs", nargs="+")
    ap.add_argument("--network", default="AS8075")
    ap.add_argument("--frame", default="data/frame.csv")
    ap.add_argument("--out", default="data/panel-WA.csv")
    ap.add_argument("--files", default="results/WA-files.txt")
    a = ap.parse_args()

    frame = {r["origin"] for r in csv.DictReader(open(a.frame))}
    shop_shard: dict[str, str] = {}
    rows, seen, waves, dropped = [], set(), [], []
    for d in map(Path, a.dirs):
        for v in sorted(d.glob("vantage-*.json"), key=lambda p: int(p.stem.split("-")[1])):
            i = v.stem.split("-")[1]
            tag = f"{d.name}-{i}"
            if network(v) != a.network:
                dropped.append(tag)
                continue
            for s in csv.DictReader(open(d / f"shops-{i}.csv")):
                if s["origin"] in shop_shard:
                    sys.exit(f"{s['origin']} is in both {shop_shard[s['origin']]} and {tag}")
                shop_shard[s["origin"]] = tag
            for r in csv.DictReader(open(d / f"panel-{i}.csv")):
                if r["url"] in seen:
                    continue
                seen.add(r["url"])
                rows.append({k: r.get(k, "") for k in COLUMNS})
            waves.append(str(d / f"wave-{i}.jsonl"))

    missing = frame - set(shop_shard)
    extra = set(shop_shard) - frame
    if missing or extra:
        sys.exit(f"coverage: {len(missing)} frame shops have no kept shard, {len(extra)} kept shops are not in the frame")

    with open(a.out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(rows)
    Path(a.files).write_text("\n".join(waves) + "\n")
    print(f"kept {len(waves)} shards, dropped {len(dropped)} ({', '.join(dropped)}); "
          f"{len(shop_shard)} shops, {len(rows)} pages on {len({r['site'] for r in rows})} sites -> {a.out}; "
          f"wave files -> {a.files}", file=sys.stderr)


if __name__ == "__main__":
    main()
