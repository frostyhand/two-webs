#!/usr/bin/env python3
"""Can an AI agent read your return policy?

For each site: read robots.txt, find product pages through the site's own sitemaps
(falling back to product-looking links on the home page), fetch up to N of them and
record which machine-readable shopping facts they publish in schema.org markup
(JSON-LD, microdata or RDFa): price, availability, barcode (GTIN), shipping details
and merchant return policy. The home page is checked for an Organization-level
return policy too, which Google also accepts.

Read-only. Respects robots.txt for the AgenticWebCensus token. One request at a time
per site, with a pause between requests.

Usage:
  .venv/bin/python study/crawl.py --list data/panel.csv --out results/run.jsonl
  .venv/bin/python study/crawl.py --sites target.com,walmart.com --out results/try.jsonl
"""
from __future__ import annotations

import argparse
import asyncio
import gzip
import hashlib
import json
import random
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse
from protego import Protego

import extruct
import httpx
from lxml import etree, html as lhtml

VERSION = "0.1.0"
UA = f"AgenticWebCensus/{VERSION} (+https://github.com/frostyhand/agentic-web-census; research; read-only; two-webs product check)"
UA_TOKEN = "AgenticWebCensus"
TIMEOUT = 12.0
MAX_PAGE = 3 * 1024 * 1024
MAX_SITEMAP = 8 * 1024 * 1024
PAUSE = 0.6  # seconds between requests to the same site
PAGES_PER_SITE = 4
MAX_CHILD_SITEMAPS = 4

PRODUCT_SITEMAP_RE = re.compile(r"product|prod[-_]|pdp|/items?[-_/.]|sku|catalog", re.I)
SKIP_SITEMAP_RE = re.compile(r"blog|article|news|post|page[-_]|categor|collection|brand|store[-_]?locat|video|image|review|faq|help", re.I)
PRODUCT_URL_RE = re.compile(
    r"/products?/[^/?#]+|/p/[^/?#]+|/dp/[A-Z0-9]{10}|/ip/[^?#]+/\d+|/pd/|/prd/|/item/|/sku/|"
    r"-p-\d+|/product-detail|\.product\.\d+\.html|product\.do|/\d{6,}\.(?:html?|p)$|/[^/]+/\d{7,}$",
    re.I,
)
NOT_PRODUCT_RE = re.compile(r"/(?:reviews?|ratings?|questions?|qa|help|article|support|blog|news|stores?|store-locator|account|cart|checkout|search|collections?|category|categories|c)/", re.I)
WALL_STATUSES = {401, 403, 405, 429, 503}
WALL_BODY_RE = re.compile(
    r"Just a moment\.\.\.|cf-chl|challenge-platform|px-captcha|_pxCaptcha|Access Denied</|"
    r"Request unsuccessful\. Incapsula|perimeterx|datadome|captcha-delivery|Pardon Our Interruption|Robot or human\?|<title>Access Denied",
    re.I,
)
SCHEMA = re.compile(r"^(?:https?://)?schema\.org/", re.I)


# ---------- HTTP ----------

class Site:
    def __init__(self, client: httpx.AsyncClient, origin: str):
        self.client = client
        self.origin = origin
        self.last = 0.0
        self.log: list[dict] = []

    async def get(self, url: str, cap: int = MAX_PAGE) -> dict:
        wait = self.last + PAUSE - time.monotonic()
        if wait > 0:
            await asyncio.sleep(wait)
        rec = {"url": url}
        try:
            async with self.client.stream("GET", url, headers={"user-agent": UA, "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}) as r:
                buf = bytearray()
                async for chunk in r.aiter_bytes():
                    buf += chunk
                    if len(buf) > cap:
                        rec["truncated"] = True
                        break
                rec.update(status=r.status_code, final=str(r.url), type=r.headers.get("content-type", "").lower(), body=bytes(buf))
        except Exception as e:  # network errors, timeouts, TLS
            rec.update(status=None, error=type(e).__name__)
        self.last = time.monotonic()
        self.log.append({k: rec.get(k) for k in ("url", "status", "error")})
        return rec


def text_of(r: dict) -> str:
    b = r.get("body") or b""
    if b[:2] == b"\x1f\x8b":
        try:
            b = gzip.decompress(b)
        except Exception:
            pass
    return b.decode("utf-8", errors="replace")


def walled(r: dict) -> bool:
    if r.get("status") in WALL_STATUSES:
        return True
    return r.get("status") == 200 and bool(WALL_BODY_RE.search(text_of(r)[:20000])) and "schema.org" not in text_of(r)


def reg_domain(host: str) -> str:
    parts = host.lower().split(".")
    if len(parts) >= 3 and parts[-2] in {"co", "com", "org", "net"} and len(parts[-1]) == 2:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def same_site(url: str, origin: str) -> bool:
    try:
        return reg_domain(urlparse(url).hostname or "") == reg_domain(urlparse(origin).hostname or "")
    except Exception:
        return False


class Robots:
    """robots.txt with wildcard support (Protego follows Google's matching rules)."""
    def __init__(self, text: str):
        self.p = Protego.parse(text)

    def allowed(self, url: str) -> bool:
        return self.p.can_fetch(url, UA_TOKEN)


# ---------- product URL discovery ----------

def locs(xml_text: str) -> list[str]:
    try:
        root = etree.fromstring(xml_text.encode("utf-8"), parser=etree.XMLParser(recover=True, huge_tree=True))
    except Exception:
        return []
    if root is None:
        return []
    return [e.text.strip() for e in root.iter() if isinstance(e.tag, str) and e.tag.endswith("loc") and e.text]


def is_index(xml_text: str) -> bool:
    return "<sitemapindex" in xml_text[:3000].lower()


async def discover(site: Site, robots_sitemaps: list[str], home_html: str | None, rp: "Robots") -> tuple[list[str], str]:
    """Return candidate product URLs and how they were found."""
    # Sitemaps the site lists in robots.txt are an invitation to crawlers, so they and their children are read
    # even where a robots rule would match the sitemap path. Product pages always obey robots.txt.
    advertised = bool(robots_sitemaps)
    seeds = robots_sitemaps or [urljoin(site.origin, "/sitemap.xml"), urljoin(site.origin, "/sitemap_index.xml")]
    seeds = sorted(dict.fromkeys(seeds), key=lambda u: 0 if PRODUCT_SITEMAP_RE.search(urlparse(u).path) else 1)
    seen: set[str] = set()
    product_sitemap_urls: list[str] = []
    other_urls: list[str] = []
    queue = list(dict.fromkeys(seeds))[:6]
    fetched = 0
    while queue and fetched < MAX_CHILD_SITEMAPS + len(seeds[:6]):
        sm = queue.pop(0)
        if sm in seen or not same_site(sm, site.origin):
            continue
        if not (advertised or rp.allowed(sm)):
            continue
        seen.add(sm)
        r = await site.get(sm, cap=MAX_SITEMAP)
        fetched += 1
        if r.get("status") != 200:
            continue
        t = text_of(r)
        found = locs(t)
        if is_index(t):
            kids = [u for u in found if same_site(u, site.origin)]
            prod = [u for u in kids if PRODUCT_SITEMAP_RE.search(urlparse(u).path)]
            rest = [u for u in kids if u not in prod and not SKIP_SITEMAP_RE.search(urlparse(u).path)]
            # product sitemaps first; otherwise a couple of generic ones
            queue = prod[:MAX_CHILD_SITEMAPS] + queue + rest[:2]
        else:
            urls = [u for u in found if same_site(u, site.origin)]
            if PRODUCT_SITEMAP_RE.search(urlparse(sm).path):
                product_sitemap_urls += urls
            else:
                other_urls += urls
        if len(product_sitemap_urls) >= 200:
            break
    if product_sitemap_urls:
        return product_sitemap_urls, "product_sitemap"
    pat = [u for u in other_urls if PRODUCT_URL_RE.search(urlparse(u).path) and not NOT_PRODUCT_RE.search(urlparse(u).path)]
    if pat:
        return pat, "sitemap_pattern"
    if home_html:
        try:
            doc = lhtml.fromstring(home_html)
            hrefs = {urljoin(site.origin, h).split("#")[0] for h in doc.xpath("//a/@href")}
            links = [u for u in hrefs if same_site(u, site.origin) and PRODUCT_URL_RE.search(urlparse(u).path) and not NOT_PRODUCT_RE.search(urlparse(u).path)]
            if links:
                return sorted(links), "home_links"
        except Exception:
            pass
    return [], "none"


# ---------- structured data ----------

def types_of(node: dict) -> set[str]:
    t = node.get("@type") or node.get("type") or []
    if isinstance(t, str):
        t = [t]
    out = set()
    for x in t:
        if isinstance(x, str):
            out.add(SCHEMA.sub("", x).split("/")[-1])
    return out


def walk(x, out: list[dict]):
    if isinstance(x, dict):
        out.append(x)
        for v in x.values():
            walk(v, out)
    elif isinstance(x, list):
        for v in x:
            walk(v, out)


def as_list(v):
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


def prop(node: dict, name: str):
    """Fetch a property whether written as 'name' or 'http://schema.org/name'."""
    if name in node:
        return node[name]
    for k, v in node.items():
        if isinstance(k, str) and SCHEMA.sub("", k) == name:
            return v
    return None


def nonempty(v) -> bool:
    if v is None:
        return False
    if isinstance(v, (list, tuple)):
        return any(nonempty(x) for x in v)
    if isinstance(v, dict):
        return bool(v)
    return str(v).strip() != ""


def extract_nodes(html_text: str, url: str) -> tuple[list[dict], list[str]]:
    syntaxes_found = []
    nodes: list[dict] = []
    try:
        data = extruct.extract(html_text, base_url=url, syntaxes=["json-ld", "microdata", "rdfa"], uniform=True, errors="ignore")
    except Exception:
        data = {}
    for syn in ("json-ld", "microdata", "rdfa"):
        items = data.get(syn) or []
        before = len(nodes)
        walk(items, nodes)
        if any(types_of(n) for n in nodes[before:]):
            syntaxes_found.append(syn)
    return nodes, syntaxes_found


def resolve(v, by_id: dict) -> list[dict]:
    out = []
    for x in as_list(v):
        if isinstance(x, dict):
            if set(x.keys()) <= {"@id"} and x.get("@id") in by_id:
                out.append(by_id[x["@id"]])
            else:
                out.append(x)
        elif isinstance(x, str) and x in by_id:
            out.append(by_id[x])
    return out


def return_policy_detail(policies: list[dict]) -> dict:
    """Is the return window machine-usable? Google requires a category, and days for a finite window."""
    d = {"present": bool(policies), "category": None, "days": None, "usable_window": False, "country": False, "fees": False,
         "seasonal": []}
    for p in policies:
        for o in as_list(prop(p, "returnPolicySeasonalOverride")):
            if isinstance(o, dict):
                d["seasonal"].append({k: str(as_list(prop(o, k))[0]) for k in ("startDate", "endDate", "merchantReturnDays", "returnPolicyCategory") if nonempty(prop(o, k))})
        cat = prop(p, "returnPolicyCategory")
        cat = SCHEMA.sub("", str(as_list(cat)[0])) if nonempty(cat) else None
        if isinstance(cat, str) and "/" in cat:
            cat = cat.split("/")[-1]
        days = prop(p, "merchantReturnDays")
        days = as_list(days)[0] if nonempty(days) else None
        d["category"] = d["category"] or cat
        d["days"] = d["days"] if d["days"] is not None else days
        d["country"] = d["country"] or nonempty(prop(p, "applicableCountry"))
        d["fees"] = d["fees"] or nonempty(prop(p, "returnFees")) or nonempty(prop(p, "returnShippingFeesAmount"))
        if cat in ("MerchantReturnUnlimitedWindow", "MerchantReturnNotPermitted"):
            d["usable_window"] = True
        elif nonempty(days) and re.match(r"^\s*\d+", str(days)):
            d["usable_window"] = True
        elif nonempty(days) and re.match(r"^\d{4}-\d{2}-\d{2}", str(days)):
            d["usable_window"] = True  # a fixed last-return date (common for holiday windows)
    return d


def analyse_product_page(html_text: str, url: str) -> dict:
    nodes, syntaxes = extract_nodes(html_text, url)
    by_id = {n["@id"]: n for n in nodes if isinstance(n.get("@id"), str) and len(n) > 1}
    products = [n for n in nodes if types_of(n) & {"Product", "ProductGroup", "IndividualProduct", "ProductModel", "Vehicle", "Book"}]
    offers = []
    for p in products:
        offers += resolve(prop(p, "offers"), by_id)
    offers += [n for n in nodes if types_of(n) & {"Offer", "AggregateOffer"} and n not in offers]

    def any_prop(objs, names):
        return any(nonempty(prop(o, n)) for o in objs for n in names)

    price = any_prop(offers, ["price", "lowPrice", "highPrice"]) or any(
        nonempty(prop(ps, "price")) for o in offers for ps in resolve(prop(o, "priceSpecification"), by_id)
    )
    availability = any_prop(offers, ["availability"])
    gtin = any_prop(products + offers, ["gtin", "gtin8", "gtin12", "gtin13", "gtin14", "isbn"])
    mpn_sku = any_prop(products + offers, ["mpn", "sku"])
    ship = []
    for o in offers:
        ship += resolve(prop(o, "shippingDetails"), by_id)
    ship_delivery = any(nonempty(prop(s, "deliveryTime")) for s in ship)
    ship_rate = any(nonempty(prop(s, "shippingRate")) for s in ship)
    rp = []
    for o in offers + products:
        rp += resolve(prop(o, "hasMerchantReturnPolicy"), by_id)
    rp += [n for n in nodes if "MerchantReturnPolicy" in types_of(n) and n not in rp]
    og_product = bool(re.search(r'<meta[^>]+property=["\']og:type["\'][^>]+content=["\'](?:og:)?product', html_text[:200000], re.I))
    return {
        "url": url,
        "syntaxes": syntaxes,
        "product": bool(products),
        "offer": bool(offers),
        "price": bool(price),
        "availability": bool(availability),
        "gtin": bool(gtin),
        "mpn_or_sku": bool(mpn_sku),
        "shipping": bool(ship),
        "shipping_delivery_time": ship_delivery,
        "shipping_rate": ship_rate,
        "return_policy": return_policy_detail(rp),
        "og_product": og_product,
    }


def analyse_home(html_text: str, url: str) -> dict:
    nodes, syntaxes = extract_nodes(html_text, url)
    by_id = {n["@id"]: n for n in nodes if isinstance(n.get("@id"), str) and len(n) > 1}
    orgs = [n for n in nodes if types_of(n) & {"Organization", "OnlineStore", "OnlineBusiness", "Store", "LocalBusiness", "Corporation"}]
    rp = []
    for o in orgs:
        rp += resolve(prop(o, "hasMerchantReturnPolicy"), by_id)
    ship = []
    for o in orgs:
        ship += resolve(prop(o, "hasShippingService"), by_id)
    return {
        "syntaxes": syntaxes,
        "organization": bool(orgs),
        "org_return_policy": return_policy_detail(rp),
        "org_shipping_service": bool(ship),
    }


PLATFORM_SIGNS = [
    ("shopify", re.compile(r"cdn\.shopify\.com|Shopify\.theme|myshopify\.com", re.I)),
    ("woocommerce", re.compile(r"woocommerce", re.I)),
    ("bigcommerce", re.compile(r"bigcommerce\.com|cdn\d*\.bigcommerce", re.I)),
    ("magento", re.compile(r"mage/cookies|Magento_", re.I)),
    ("salesforce_commerce", re.compile(r"demandware\.(?:static|store)|/on/demandware", re.I)),
    ("wix", re.compile(r"static\.wixstatic\.com|wix-ecommerce", re.I)),
    ("squarespace", re.compile(r"squarespace-cdn\.com|static1\.squarespace", re.I)),
]


# ---------- per-site run ----------

async def scan(client: httpx.AsyncClient, origin: str, panel: str) -> dict:
    origin = origin.rstrip("/")
    if not origin.startswith("http"):
        origin = "https://" + origin
    site = Site(client, origin)
    rec = {"origin": origin, "panel": panel, "v": VERSION, "ts": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    r = await site.get(origin + "/robots.txt", cap=512 * 1024)
    if r.get("status") is None and not urlparse(origin).hostname.startswith("www."):
        alt = origin.replace("://", "://www.", 1)
        r2 = await site.get(alt + "/robots.txt", cap=512 * 1024)
        if r2.get("status") is not None:
            origin, site.origin, r = alt, alt, r2
            rec["origin_used"] = alt
    if r.get("status") is None:
        rec["outcome"] = "unreachable"
        rec["error"] = r.get("error")
        return rec
    robots_sitemaps: list[str] = []
    if r.get("status") == 200 and "html" not in r.get("type", ""):
        body = text_of(r)
        rp = Robots(body)
        robots_sitemaps = [l.split(":", 1)[1].strip() for l in body.splitlines() if l.strip().lower().startswith("sitemap:")]
    elif r.get("status") in WALL_STATUSES or walled(r) or (r.get("status") or 0) >= 500:
        # A bot wall in front of robots.txt: the rest of the site will be walled too, so it is not measured.
        # (RFC 9309 also says an unreachable 5xx robots.txt means full disallow.)
        rec["robots_walled"] = True
        rec["outcome"] = "walled"
        return rec
    else:
        rp = Robots("")
    rec["robots_status"] = r.get("status")
    if walled(r):
        rec["robots_walled"] = True
    if not rp.allowed(origin + "/"):
        rec["outcome"] = "robots_disallow"
        return rec

    home = await site.get(origin + "/")
    rec["home_status"] = home.get("status")
    home_html = None
    if walled(home):
        rec["home_walled"] = True
    elif home.get("status") == 200 and same_site(home.get("final", ""), origin):
        home_html = text_of(home)
        rec["home"] = analyse_home(home_html, home["final"])
        rec["platform"] = [n for n, rx in PLATFORM_SIGNS if rx.search(home_html[:400000])]

    cands, how = await discover(site, robots_sitemaps, home_html, rp)
    rec["discovery"] = how
    rec["candidates"] = len(cands)
    allowed = [u for u in cands if rp.allowed(u)]
    rec["candidates_allowed"] = len(allowed)
    rng = random.Random(int(hashlib.sha256(origin.encode()).hexdigest(), 16))
    sample = rng.sample(allowed, min(len(allowed), PAGES_PER_SITE * 2))
    pages = []
    walls = 0
    for u in sample:
        if len(pages) >= PAGES_PER_SITE:
            break
        p = await site.get(u)
        if walled(p):
            walls += 1
            if walls >= 3 and not pages:
                break
            continue
        if p.get("status") != 200 or "html" not in (p.get("type") or "html"):
            continue
        res = analyse_product_page(text_of(p), p["final"])
        res["status"] = p["status"]
        pages.append(res)
    rec["pages"] = pages
    rec["page_walls"] = walls
    if pages:
        rec["outcome"] = "measured"
    elif walls or rec.get("home_walled"):
        rec["outcome"] = "walled"
    elif not cands:
        rec["outcome"] = "no_product_urls"
    else:
        rec["outcome"] = "no_pages_fetched"
    rec["requests"] = len(site.log)
    return rec


def read_list(path: str) -> list[tuple[str, str]]:
    out = []
    for line in Path(path).read_text().splitlines():
        if not line.strip() or line.startswith("#") or line.startswith("origin,"):
            continue
        parts = [p.strip() for p in line.split(",")]
        out.append((parts[0], parts[1] if len(parts) > 1 else ""))
    return out


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--list")
    ap.add_argument("--sites")
    ap.add_argument("--panel", default="")
    ap.add_argument("--out", required=True)
    ap.add_argument("--concurrency", type=int, default=40)
    a = ap.parse_args()
    todo = [(s, a.panel) for s in a.sites.split(",")] if a.sites else read_list(a.list)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if out.exists():
        for l in out.read_text().splitlines():
            try:
                done.add(json.loads(l)["input"])
            except Exception:
                pass
    todo = [t for t in todo if t[0] not in done]
    sem = asyncio.Semaphore(a.concurrency)
    t0 = time.time()
    n = 0
    limits = httpx.Limits(max_connections=a.concurrency * 2, max_keepalive_connections=a.concurrency)
    async with httpx.AsyncClient(follow_redirects=True, timeout=TIMEOUT, limits=limits, http2=False) as client:
        with out.open("a") as f:
            async def one(item):
                nonlocal n
                async with sem:
                    try:
                        rec = await asyncio.wait_for(scan(client, item[0], item[1]), timeout=240)
                    except Exception as e:
                        rec = {"origin": item[0], "panel": item[1], "outcome": "error", "error": type(e).__name__}
                    rec["input"] = item[0]
                    f.write(json.dumps(rec) + "\n")
                    f.flush()
                    n += 1
                    if n % 100 == 0:
                        print(f"{n}/{len(todo)} in {int(time.time() - t0)}s", file=sys.stderr)
            await asyncio.gather(*(one(t) for t in todo))
    print(f"done: {n} sites in {int(time.time() - t0)}s -> {out}", file=sys.stderr)


if __name__ == "__main__":
    asyncio.run(main())
