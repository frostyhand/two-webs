#!/usr/bin/env python3
"""One wave of the Black Friday price check.

For every panel page: (1) raw fetch with the honest research user agent, (2) headless Chrome with
that user agent, (3) the same headless Chrome with its default user agent. Records markup offer
prices for all three and the price shown on the page for both browser views. Verdicts are computed
later by summarise.py, so this file only records what was served.

Read-only. robots.txt for the AgenticWebCensus token is re-read every wave and applies to every view.
One page at a time per site; at most 3 pages per site.

Usage:
  python study/wave.py --panel data/panel.csv --wave W0 --out results/W0.jsonl [--shard 0 --shards 4] [--sites a.com,b.com]
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import hashlib
import json
import random
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import httpx
from playwright.async_api import async_playwright

sys.path.insert(0, str(Path(__file__).parent))
from markup import UA, Robots, offer_prices, text_of, walled  # noqa: E402

TIMEOUT = 15.0
MAX_PAGE = 4 * 1024 * 1024
PAUSE = 1.0
SETTLE_MS = 2500
LATE_MS = 3500
SITE_CONCURRENCY = 4

# Reads the shown price from the rendered page. Kept in one place so every wave uses the same rule.
SHOWN_PRICE_JS = r"""
() => {
  const RX = /(?:US\s*)?\$\s?(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d{2}))?/;
  const BEFORE_BAD = /(payments? of|installments? of|pay in \d|or \d+ ?x|over|orders?|earn|save|saving|reward|credit|from|starting at|as low as|up to|with (?:coupon|code)|use code|buy \d+\+?)\s*$/i;
  const AFTER_BAD = /^\s*(\/\s?mo|per month|a month|\/month|off\b|\+|or more|back|in rewards|reward|credit|cash back|\/\s?(?:ea|each|day|unit|ct|count|oz|lb|g|pc|piece|chew|serving)\b|each\b|per\b|a day|with (?:coupon|code))/i;
  const BAD_BLOCK = /related|recommend|upsell|cross-?sell|you-may|may-also|also-like|complete-the|carousel|slider|bundle|tier|quantity-break|volume|coupon|promo|recently|frequently/i;
  const inBadBlock = (el) => {
    for (let e = el, i = 0; e && i < 10; e = e.parentElement, i++) {
      if (e.tagName === 'TABLE') return true;
      const k = ((typeof e.className === 'string' ? e.className : '') + ' ' + (e.id || '')).slice(0, 300);
      if (BAD_BLOCK.test(k)) return true;
    }
    return false;
  };
  const h1el = document.querySelector('h1');
  const h1r = h1el ? h1el.getBoundingClientRect() : null;
  const h1y = h1r ? h1r.top + window.scrollY : null;
  const h1x = h1r ? h1r.left : null;
  const PREFIX_OK = /^(?:sale|now|price|our price|sale price|regular price|reg\.?|was|today|current price|special price|offer|deal|your price|member price)?[:\s]*$/i;
  const struck = (el) => {
    for (let e = el, i = 0; e && i < 5; e = e.parentElement, i++) {
      const tag = e.tagName;
      if (tag === 'S' || tag === 'DEL' || tag === 'STRIKE') return true;
      const d = getComputedStyle(e).textDecorationLine || '';
      if (d.includes('line-through')) return true;
    }
    return false;
  };
  const maxFont = (el) => {
    let m = parseFloat(getComputedStyle(el).fontSize) || 0;
    for (const c of el.querySelectorAll('*')) m = Math.max(m, parseFloat(getComputedStyle(c).fontSize) || 0);
    return m;
  };
  const cands = [];
  for (const el of document.body ? document.body.querySelectorAll('*') : []) {
    if (['SCRIPT', 'STYLE', 'NOSCRIPT', 'OPTION', 'SELECT', 'TEMPLATE'].includes(el.tagName)) continue;
    const t = (el.innerText || '').replace(/\s+/g, ' ').trim();
    if (!t || t.length > 40) continue;
    const m = t.match(RX);
    if (!m) continue;
    const r = el.getBoundingClientRect();
    if (r.width < 1 || r.height < 1) continue;
    const y = r.top + window.scrollY;
    if (y > 1400 || y < 0) continue;
    const st = getComputedStyle(el);
    if (st.visibility === 'hidden' || st.display === 'none' || parseFloat(st.opacity) === 0) continue;
    // innermost element holding the whole amount wins
    let inner = false;
    for (const c of el.children) {
      const ct = (c.innerText || '').replace(/\s+/g, ' ').trim();
      const cm = ct.match(RX);
      if (cm && cm[0] === m[0]) { inner = true; break; }
    }
    if (inner) continue;
    const before = t.slice(0, m.index);
    if (!PREFIX_OK.test(before)) continue;
    const after = t.slice(m.index + m[0].length);
    if (after.replace(/[\s*†]/g, '').length > 12) continue;
    // context from the parent, for split texts like "4 payments of <span>$12.50</span>"
    const p = el.parentElement;
    const pt = p ? (p.innerText || '').replace(/\s+/g, ' ') : '';
    const at = pt.indexOf(m[0]);
    if (at >= 0) {
      if (BEFORE_BAD.test(pt.slice(Math.max(0, at - 30), at))) continue;
      if (AFTER_BAD.test(pt.slice(at + m[0].length, at + m[0].length + 20))) continue;
    }
    if (BEFORE_BAD.test(before) || AFTER_BAD.test(after)) continue;
    if (inBadBlock(el)) continue;
    const dollars = m[1].replace(/,/g, '');
    const cents = m[2] || null;
    const value = parseFloat(dollars + '.' + (cents || '00'));
    if (!(value >= 0.5)) continue;
    cands.push({text: t, amount: m[0], value, digits: dollars + (cents || ''), cents_shown: !!cents,
                font: Math.round(maxFont(el) * 10) / 10, y: Math.round(y), struck: struck(el),
                near: h1y === null ? 1 : ((y >= h1y - 150 && y <= h1y + 700 && Math.abs(r.left - h1x) < 500) ? 1 : 0)});
  }
  const live = cands.filter(c => !c.struck);
  live.sort((a, b) => (b.near - a.near) || (b.font - a.font) || (a.y - b.y));
  const was = cands.filter(c => c.struck && c.near).map(c => c.value);
  // Stock as a shopper sees it: sold-out wording near the top, and whether an add-to-cart control is enabled.
  const top = (document.body ? document.body.innerText : '').slice(0, 6000);
  const soldOut = /\b(sold out|out of stock|currently unavailable|no longer available|temporarily unavailable|product unavailable|not available in (?:the )?united states|vote to restock|notify me when (?:it'?s )?(?:back|available))\b/i.test(top);
  // Wording that means the shopper cannot buy this item at all, whatever the cart button says.
  const unavailable = /\b(not available in (?:the )?united states|product unavailable|no longer available|vote to restock|discontinued)\b/i.test(top);
  let cart = null, best = Infinity;
  for (const b of document.querySelectorAll('button, input[type=submit], a[role=button]')) {
    const bt = ((b.innerText || b.value || '') + ' ' + (b.getAttribute('aria-label') || '')).trim();
    if (!/add to (cart|bag|basket)|buy now/i.test(bt)) continue;
    const r = b.getBoundingClientRect();
    if (r.width < 1 || r.height < 1 || inBadBlock(b)) continue;
    const d = h1y === null ? 0 : Math.abs(r.top + window.scrollY - h1y);
    if (d < best) { best = d; cart = !(b.disabled || b.getAttribute('aria-disabled') === 'true'); }
  }
  return {shown: live[0] || null, runner_up: live[1] || null, was: [...new Set(was)].slice(0, 5),
          sold_out_text: soldOut, unavailable_text: unavailable, cart_enabled: cart,
          n_candidates: cands.length, h1: (document.querySelector('h1')?.innerText || '').trim().slice(0, 120),
          ua: navigator.userAgent};
}
"""


def read_panel(path: str, sites: set[str] | None, shard: int, shards: int) -> dict[str, list[dict]]:
    by: dict[str, list[dict]] = {}
    for row in csv.DictReader(open(path)):
        if sites and row["site"] not in sites:
            continue
        by.setdefault(row["site"], []).append(row)
    keys = sorted(by)
    keys = [k for i, k in enumerate(keys) if i % shards == shard]
    return {k: by[k] for k in keys}


async def raw_get(client: httpx.AsyncClient, url: str) -> dict:
    rec = {}
    try:
        async with client.stream("GET", url, headers={"user-agent": UA, "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8", "accept-language": "en-US,en;q=0.9"}) as r:
            buf = bytearray()
            async for chunk in r.aiter_bytes():
                buf += chunk
                if len(buf) > MAX_PAGE:
                    break
            rec.update(status=r.status_code, final=str(r.url), body=bytes(buf))
    except Exception as e:
        rec.update(status=None, error=type(e).__name__)
    return rec


async def shopify_json(client: httpx.AsyncClient, url: str, rp) -> dict:
    """Shopify's public product JSON (what catalog-reading agents and feeds use)."""
    u = urlparse(url)
    jurl = f"{u.scheme}://{u.netloc}{u.path.rstrip('/')}.js"
    if not rp.allowed(jurl):
        return {"robots_disallow": True}
    r = await raw_get(client, jurl)
    rec = {"status": r.get("status")}
    if r.get("status") != 200:
        return rec
    try:
        d = json.loads(text_of(r.get("body")))
        vs = d.get("variants") or []
        # .js prices are integer cents
        rec["price"] = round(d["price"] / 100, 2) if isinstance(d.get("price"), (int, float)) else None
        rec["compare_at"] = round(d["compare_at_price"] / 100, 2) if d.get("compare_at_price") else None
        rec["available"] = d.get("available")
        rec["variant_prices"] = sorted({round(v["price"] / 100, 2) for v in vs if isinstance(v.get("price"), (int, float))})[:20]
    except Exception as e:
        rec["error"] = type(e).__name__
    await asyncio.sleep(PAUSE)
    return rec


async def browser_view(browser, ua: str | None, urls: list[str]) -> dict[str, dict]:
    kw = {"locale": "en-US", "timezone_id": "America/New_York", "viewport": {"width": 1280, "height": 900}}
    if ua:
        kw["user_agent"] = ua
    ctx = await browser.new_context(**kw)
    await ctx.route("**/*", lambda route: route.abort() if route.request.resource_type in ("image", "media", "font") else route.continue_())
    page = await ctx.new_page()
    out = {}
    for url in urls:
        rec: dict = {}
        try:
            resp = await page.goto(url, wait_until="load", timeout=30000)
            status = resp.status if resp else None
            # Read after the page settles. A script redirect mid-read, or a price drawn late, gets one more try.
            for attempt in (1, 2):
                await page.wait_for_timeout(SETTLE_MS if attempt == 1 else LATE_MS)
                try:
                    if attempt == 2:
                        await page.wait_for_load_state("load", timeout=15000)
                    html = await page.content()
                    rec.update(status=status, final=page.url, attempts=attempt)
                    if walled(status, html, page.url):
                        rec["walled"] = True
                        break
                    rec["markup"] = offer_prices(html, page.url)
                    rec["page"] = await page.evaluate(SHOWN_PRICE_JS)
                except Exception as e:
                    if attempt == 2:
                        raise
                    rec["retry_reason"] = type(e).__name__
                    continue
                if rec["page"].get("shown"):
                    break
        except Exception as e:
            rec["error"] = type(e).__name__
        out[url] = rec
        await asyncio.sleep(PAUSE)
    await ctx.close()
    return out


async def do_site(site: str, rows: list[dict], client, browser, wave: str) -> list[dict]:
    if True:  # one site at a time is handled by the caller
        origin = "https://" + urlparse(rows[0]["url"]).hostname
        robots = await raw_get(client, origin + "/robots.txt")
        rtext = text_of(robots.get("body")) if robots.get("status") == 200 else ""
        rp = Robots(rtext if "<html" not in rtext[:500].lower() else "")
        recs = []
        urls = []
        for row in rows:
            base = {"wave": wave, "site": site, "panel": row["panel"], "platform": row["platform"], "url": row["url"],
                    "ts": datetime.now(timezone.utc).isoformat(timespec="seconds")}
            if not rp.allowed(row["url"]):
                base["robots_disallow"] = True
                recs.append(base)
                continue
            r = await raw_get(client, row["url"])
            raw = {"status": r.get("status"), "final": r.get("final"), "error": r.get("error")}
            if r.get("status") is not None:
                html = text_of(r.get("body"))
                if walled(r["status"], html, r.get("final") or ""):
                    raw["walled"] = True
                elif r["status"] == 200:
                    raw["markup"] = offer_prices(html, r.get("final") or row["url"])
            base["raw"] = raw
            if re.search(r"/products/[^/?#]+", row["url"]):
                base["json"] = await shopify_json(client, row["url"], rp)
            recs.append(base)
            urls.append(row["url"])
            await asyncio.sleep(PAUSE)
        if urls:
            arms = [("agent", UA), ("plain", None)]
            random.Random(int(hashlib.sha256((site + wave).encode()).hexdigest(), 16)).shuffle(arms)
            got = {}
            for name, ua in arms:
                try:
                    got[name] = await browser_view(browser, ua, urls)
                except Exception as e:
                    got[name] = {u: {"error": type(e).__name__} for u in urls}
            for rec in recs:
                if rec["url"] in urls:
                    rec["agent"] = got["agent"].get(rec["url"])
                    rec["plain"] = got["plain"].get(rec["url"])
                    rec["arm_order"] = [a for a, _ in arms]
        return recs


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--panel", default="data/panel.csv")
    ap.add_argument("--wave", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--sites")
    ap.add_argument("--shard", type=int, default=0)
    ap.add_argument("--shards", type=int, default=1)
    ap.add_argument("--concurrency", type=int, default=SITE_CONCURRENCY)
    a = ap.parse_args()
    panel = read_panel(a.panel, set(a.sites.split(",")) if a.sites else None, a.shard, a.shards)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if out.exists():
        done = {json.loads(l)["site"] for l in out.read_text().splitlines() if l.strip()}
    todo = {k: v for k, v in panel.items() if k not in done}
    print(f"{a.wave}: {len(todo)} sites, {sum(len(v) for v in todo.values())} pages", file=sys.stderr)
    sem = asyncio.Semaphore(a.concurrency)
    t0, n = time.time(), 0
    async with httpx.AsyncClient(follow_redirects=True, timeout=TIMEOUT) as client, async_playwright() as pw:
        browser = await pw.chromium.launch(channel="chrome", headless=True)
        with out.open("a") as f:
            async def one(site, rows):
                nonlocal n
                try:
                    async with sem:
                        recs = await asyncio.wait_for(do_site(site, rows, client, browser, a.wave), timeout=600)
                except Exception as e:
                    recs = [{"wave": a.wave, "site": site, "panel": r["panel"], "url": r["url"], "error": type(e).__name__} for r in rows]
                for rec in recs:
                    f.write(json.dumps(rec) + "\n")
                f.flush()
                n += 1
                if n % 25 == 0:
                    print(f"{n}/{len(todo)} sites in {int(time.time() - t0)}s", file=sys.stderr)
            await asyncio.gather(*(one(k, v) for k, v in todo.items()))
        await browser.close()
    print(f"done: {n} sites in {int(time.time() - t0)}s -> {out}", file=sys.stderr)


if __name__ == "__main__":
    asyncio.run(main())
