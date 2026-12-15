#!/usr/bin/env python3
"""Hand-check helper: open pages from a US residential exit in a real Chrome (default UA), save a screenshot
of the top of each page and its visible text, so a person can read the shown price, sale price and stock.

Proxy settings come from the SERP project's .env (SERPINTEL_PROXY_*); credentials are never printed.
Usage: python study/handcheck.py results/PILOT/handcheck/urls.txt results/PILOT/handcheck

Each page is appended to handcheck.jsonl as it is done, so a stopped run resumes where it left off (pages that errored are tried again);
handcheck.json (all pages) is written at the end.
"""
from __future__ import annotations

import asyncio
import json
import re
import secrets
import sys
from pathlib import Path
from urllib.parse import urlparse

from playwright.async_api import async_playwright

WORKERS = 4
MAX_STREAK = 8
ENV = Path("/Users/tj/Downloads/code/SERP/.env")


def proxy() -> dict:
    env = {}
    for line in ENV.read_text().splitlines():
        m = re.match(r'^\s*(SERPINTEL_PROXY_[A-Z_]+)\s*=\s*"?([^"]*)"?\s*$', line)
        if m:
            env[m.group(1)] = m.group(2)
    url = env["SERPINTEL_PROXY_TEMPLATE"].format(
        asn="", user=env["SERPINTEL_PROXY_USER"], password=env["SERPINTEL_PROXY_PASSWORD"],
        host=env["SERPINTEL_PROXY_HOST"], port=env["SERPINTEL_PROXY_PORT"], country="us", session=secrets.token_hex(6))
    u = urlparse(url)
    return {"server": f"{u.scheme}://{u.hostname}:{u.port}", "username": u.username or "", "password": u.password or ""}


async def main(listfile: str, outdir: str):
    urls = [u.strip() for u in open(listfile) if u.strip()]
    out = Path(outdir)
    (out / "screens").mkdir(parents=True, exist_ok=True)
    done = {}
    part = out / "handcheck.jsonl"
    if part.exists():
        for line in part.read_text().splitlines():
            if line.strip():
                r = json.loads(line)
                done[r["i"]] = r
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(channel="chrome", headless=True, proxy=proxy())
        ctx = await browser.new_context(locale="en-US", timezone_id="America/New_York", viewport={"width": 1280, "height": 1400})
        page = await ctx.new_page()
        try:
            # ip-api.com answers this Chrome with 403 and "{}" since Dec 2026; ipinfo.io over HTTPS does not.
            await page.goto("https://ipinfo.io/json", timeout=30000)
            info = json.loads(await page.inner_text("body"))
            geo = {"countryCode": info.get("country"), "regionName": info.get("region"), "isp": info.get("org")}
        except Exception as e:
            sys.exit(f"vantage check failed: {type(e).__name__}")
        print("exit:", geo)
        if geo.get("countryCode") != "US":
            sys.exit("exit is not in the US; stopping")
        todo = [(i, u) for i, u in enumerate(urls)
                if not (i in done and done[i].get("url") == u and "error" not in done[i])]

        # A bad residential exit fails every page; stop after a run of failures so the next pass draws a new exit.
        streak = {"n": 0}

        async def worker(pg) -> None:
            while todo and streak["n"] < MAX_STREAK:
                i, url = todo.pop(0)
                rec = {"i": i, "url": url}
                try:
                    # A page that timed out waiting for "load" (endless trackers) is retried on DOM ready plus a longer settle.
                    slow = (done.get(i) or {}).get("error") == "TimeoutError"
                    rec["wait"] = "domcontentloaded+8s" if slow else "load+4s"
                    r = await pg.goto(url, wait_until="domcontentloaded" if slow else "load", timeout=60000)
                    await pg.wait_for_timeout(8000 if slow else 4000)
                    rec["status"] = r.status if r else None
                    rec["final"] = pg.url
                    await pg.screenshot(path=str(out / "screens" / f"{i:03d}.png"))
                    txt = await pg.evaluate("() => document.body ? document.body.innerText : ''")
                    rec["text_top"] = re.sub(r"\n{2,}", "\n", txt)[:8000]
                except Exception as e:
                    rec["error"] = type(e).__name__
                streak["n"] = streak["n"] + 1 if "error" in rec else 0
                done[i] = rec
                with part.open("a") as fh:
                    fh.write(json.dumps(rec) + "\n")
                print(i, rec.get("status"), rec.get("error", ""), url[:80])

        # Pages run WORKERS at a time; the sample has at most one page per site per stratum, so a site sees ~1 visit.
        pages = [page] + [await ctx.new_page() for _ in range(WORKERS - 1)]
        await asyncio.gather(*(worker(pg) for pg in pages))
        if streak["n"] >= MAX_STREAK:
            print(f"{MAX_STREAK} failures in a row; exit {geo} looks broken, stopping this pass")
        (out / "handcheck.json").write_text(json.dumps({"exit": geo, "pages": [done[k] for k in sorted(done)]}, indent=1))
        await browser.close()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], sys.argv[2]))
