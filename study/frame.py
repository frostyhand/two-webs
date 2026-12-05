#!/usr/bin/env python3
"""Shop frame and samples.

data/panel/shops-raw.csv (study/panel_shops.sql output) -> data/frame.csv with one platform label per origin.
--pilot N writes data/pilot-shops.csv: a stratified random sample of N shops (fixed seed).
--sample N writes data/main-shops.csv for the main panel (excludes pilot shops).
"""
from __future__ import annotations

import argparse
import csv
import random
import re
from pathlib import Path

SEED = 20261205
PLATFORMS = ["Shopify", "WooCommerce", "Magento", "BigCommerce", "Salesforce Commerce Cloud", "SAP Commerce Cloud",
             "Squarespace Commerce", "Wix eCommerce", "Shopline", "Webflow Ecommerce", "PrestaShop", "Shift4Shop",
             "nopCommerce", "HCL Commerce", "VTEX", "OpenCart", "Volusion"]
ADULT = re.compile(r"porn|xxx|xhamster|xvideo|sex|adult|nsfw|onlyfans|cam(s|girl)|escort|hentai|fetish|beeg|brazzers", re.I)
# Not shops: HTTP Archive's "Cart Functionality" fires on many media, sports and SaaS sites.
NOT_SHOP = re.compile(r"\.(gov|edu|mil)$|news|sports|fantasy|weather|bank|credit|insurance|church", re.I)
# Age-restricted shops (cannabis, vape, tobacco) are out of scope: a page check from a datacenter cannot pass their age gates.
AGE_GATED = re.compile(r"cannabis|dispensar|weed|kush|\bbud|buds|thc|cbd|vape|vapor|smoke|tobacco|cigar|hookah|kratom", re.I)


def label(techs: list[str]) -> str:
    for p in PLATFORMS:
        if p in techs:
            return "Magento" if p == "Hyva Themes" else p
    if "Amazon Webstore" in techs:
        return "Amazon Webstore"
    named = [t for t in techs if t not in ("Cart Functionality",)]
    return "other_named" if named else "cart_only"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default="data/panel/shops-raw.csv")
    ap.add_argument("--pilot", type=int, default=0)
    ap.add_argument("--sample", type=int, default=0)
    a = ap.parse_args()
    rows = []
    for r in csv.DictReader(open(a.raw)):
        host = re.sub(r"^https?://", "", r["origin"])
        if ADULT.search(host) or NOT_SHOP.search(host) or AGE_GATED.search(host):
            continue
        techs = [t for t in r["ecommerce_tech"].split("|") if t]
        rows.append({"origin": r["origin"], "us_rank": r["us_rank"], "platform": label(techs)})
    Path("data").mkdir(exist_ok=True)
    with open("data/frame.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["origin", "us_rank", "platform"])
        w.writeheader()
        w.writerows(rows)
    by: dict[str, list[dict]] = {}
    for r in rows:
        by.setdefault(r["platform"], []).append(r)
    print(f"frame: {len(rows)} origins")
    for k, v in sorted(by.items(), key=lambda kv: -len(kv[1])):
        print(f"  {len(v):6d} {k}")

    def stratified(n: int, exclude: set[str]) -> list[dict]:
        rng = random.Random(SEED + n)
        pool = {k: [r for r in v if r["origin"] not in exclude] for k, v in by.items()}
        total = sum(len(v) for v in pool.values())
        out = []
        for k, v in sorted(pool.items()):
            share = max(1, round(n * len(v) / total)) if v else 0
            out += rng.sample(v, min(share, len(v)))
        return out

    pilot_path = Path("data/pilot-shops.csv")
    if a.pilot:
        s = stratified(a.pilot, set())
        with pilot_path.open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["origin", "panel"])
            for r in s:
                w.writerow([r["origin"], f"pilot|{r['platform']}|{r['us_rank']}"])
        print(f"pilot: {len(s)} shops -> {pilot_path}")
    if a.sample:
        ex = {l.split(",")[0] for l in pilot_path.read_text().splitlines()[1:]} if pilot_path.exists() else set()
        s = stratified(a.sample, ex)
        with open("data/main-shops.csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["origin", "panel"])
            for r in s:
                w.writerow([r["origin"], f"main|{r['platform']}|{r['us_rank']}"])
        print(f"main: {len(s)} shops -> data/main-shops.csv")


if __name__ == "__main__":
    main()
