#!/usr/bin/env python3
"""Hand-check helper: open pages from a US residential exit in a real Chrome (default UA), save a screenshot
of the top of each page and its visible text, so a person can read the shown price, sale price and stock.

Proxy settings come from the SERP project's .env (SERPINTEL_PROXY_*); credentials are never printed.
Usage: python study/handcheck.py results/PILOT/handcheck/urls.txt results/PILOT/handcheck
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
    urls = [l.strip() for l in open(listfile) if l.strip()]
    out = Path(outdir)
    (out / "screens").mkdir(parents=True, exist_ok=True)
    log = []
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(channel="chrome", headless=True, proxy=proxy())
        ctx = await browser.new_context(locale="en-US", timezone_id="America/New_York", viewport={"width": 1280, "height": 1400})
        page = await ctx.new_page()
        try:
            await page.goto("http://ip-api.com/json/?fields=countryCode,regionName,isp", timeout=30000)
            geo = json.loads(await page.inner_text("body"))
        except Exception as e:
            sys.exit(f"vantage check failed: {type(e).__name__}")
        print("exit:", geo)
        if geo.get("countryCode") != "US":
            sys.exit("exit is not in the US; stopping")
        for i, url in enumerate(urls):
            rec = {"i": i, "url": url}
            try:
                r = await page.goto(url, wait_until="load", timeout=60000)
                await page.wait_for_timeout(4000)
                rec["status"] = r.status if r else None
                rec["final"] = page.url
                await page.screenshot(path=str(out / "screens" / f"{i:02d}.png"))
                txt = await page.evaluate("() => document.body ? document.body.innerText : ''")
                rec["text_top"] = re.sub(r"\n{2,}", "\n", txt)[:2500]
            except Exception as e:
                rec["error"] = type(e).__name__
            log.append(rec)
            print(i, rec.get("status"), rec.get("error", ""), url[:80])
        (out / "handcheck.json").write_text(json.dumps({"exit": geo, "pages": log}, indent=1))
        await browser.close()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], sys.argv[2]))
