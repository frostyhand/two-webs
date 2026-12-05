"""Shared helpers: honest user agent, bot-wall test, robots, and schema.org offer prices."""
from __future__ import annotations

import gzip
import re

import extruct
from protego import Protego

VERSION = "0.1.0"
UA = f"AgenticWebCensus/{VERSION} (+https://github.com/frostyhand/agentic-web-census; research; read-only; two-webs product check)"
UA_TOKEN = "AgenticWebCensus"

WALL_STATUSES = {401, 403, 405, 429, 503}
WALL_BODY_RE = re.compile(
    r"Just a moment\.\.\.|cf-chl|challenge-platform|px-captcha|_pxCaptcha|Access Denied</|"
    r"Request unsuccessful\. Incapsula|perimeterx|datadome|captcha-delivery|Pardon Our Interruption|Robot or human\?|<title>Access Denied|"
    r"noticed some unusual activity|Are you a human|verify you are (?:a )?human|Please verify you are a human",
    re.I,
)
SCHEMA = re.compile(r"^(?:https?://)?schema\.org/", re.I)
PRODUCT_TYPES = {"Product", "ProductGroup", "IndividualProduct", "ProductModel", "Vehicle", "Book"}


def text_of(body: bytes | None) -> str:
    b = body or b""
    if b[:2] == b"\x1f\x8b":
        try:
            b = gzip.decompress(b)
        except Exception:
            pass
    return b.decode("utf-8", errors="replace")


WALL_URL_RE = re.compile(r"/blocked\?|are-you-human|siteclosed\.|/captcha|/challenge|validate\.perfdrive", re.I)


def walled(status: int | None, html: str, final_url: str = "") -> bool:
    if status in WALL_STATUSES or status == 418:
        return True
    if WALL_URL_RE.search(final_url or ""):
        return True
    return status == 200 and bool(WALL_BODY_RE.search(html[:20000])) and "schema.org" not in html


class Robots:
    def __init__(self, text: str):
        self.p = Protego.parse(text)

    def allowed(self, url: str) -> bool:
        return self.p.can_fetch(url, UA_TOKEN)


# ---------- schema.org ----------

def types_of(node: dict) -> set[str]:
    t = node.get("@type") or node.get("type") or []
    if isinstance(t, str):
        t = [t]
    return {SCHEMA.sub("", x).split("/")[-1] for x in t if isinstance(x, str)}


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
    if name in node:
        return node[name]
    for k, v in node.items():
        if isinstance(k, str) and SCHEMA.sub("", k) == name:
            return v
    return None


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


def scalar(v):
    v = as_list(v)
    if not v:
        return None
    v = v[0]
    if isinstance(v, dict):
        v = v.get("@value", v.get("value"))
    return v


def to_price(v) -> float | None:
    v = scalar(v)
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return round(float(v), 2)
    s = re.sub(r"[^\d.,]", "", str(v))
    if not s:
        return None
    if "," in s and "." not in s and re.search(r",\d{2}$", s):
        s = s.replace(",", ".")  # 49,99
    s = s.replace(",", "")
    try:
        return round(float(s), 2)
    except ValueError:
        return None


def offer_prices(html: str, url: str) -> dict:
    """Every offer price in the page's markup; the first product's first offer is the headline."""
    nodes: list[dict] = []
    try:
        data = extruct.extract(html, base_url=url, syntaxes=["json-ld", "microdata", "rdfa"], uniform=True, errors="ignore")
    except Exception:
        data = {}
    for syn in ("json-ld", "microdata", "rdfa"):
        walk(data.get(syn) or [], nodes)
    by_id = {n["@id"]: n for n in nodes if isinstance(n.get("@id"), str) and len(n) > 1}
    products = [n for n in nodes if types_of(n) & PRODUCT_TYPES]
    offers: list[dict] = []
    for p in products:
        for o in resolve(prop(p, "offers"), by_id):
            if o not in offers:
                offers.append(o)
        for v in resolve(prop(p, "hasVariant"), by_id):  # ProductGroup variants
            for o in resolve(prop(v, "offers"), by_id):
                if o not in offers:
                    offers.append(o)
    offers += [n for n in nodes if types_of(n) & {"Offer", "AggregateOffer"} and n not in offers]

    out = {"products": len(products), "offers": len(offers), "headline": None, "all": [], "currencies": [],
           "strike": [], "valid_until": [], "availability": [], "return_days": [], "shipping_rate": []}
    for o in offers + products:
        for rp in resolve(prop(o, "hasMerchantReturnPolicy"), by_id):
            d = scalar(prop(rp, "merchantReturnDays"))
            try:
                d = int(float(d)) if d is not None else None
            except (TypeError, ValueError):
                d = None
            if d is not None and d not in out["return_days"]:
                out["return_days"].append(d)
    for o in offers:
        cur = scalar(prop(o, "priceCurrency"))
        price = to_price(prop(o, "price"))
        low = to_price(prop(o, "lowPrice"))
        high = to_price(prop(o, "highPrice"))
        specs = resolve(prop(o, "priceSpecification"), by_id)
        for ps in specs:
            pt = scalar(prop(ps, "priceType"))
            pt = SCHEMA.sub("", str(pt)).split("/")[-1] if pt else None
            pv = to_price(prop(ps, "price"))
            cur = cur or scalar(prop(ps, "priceCurrency"))
            if pv is None:
                continue
            if pt in ("StrikethroughPrice", "ListPrice", "MSRP", "SRP"):
                out["strike"].append(pv)
            elif price is None:
                price = pv
        av = scalar(prop(o, "availability"))
        if av:
            av = SCHEMA.sub("", str(av)).split("/")[-1]
            if av not in out["availability"]:
                out["availability"].append(av)
        for sd in resolve(prop(o, "shippingDetails"), by_id):
            for sr in resolve(prop(sd, "shippingRate"), by_id):
                v = to_price(prop(sr, "value"))
                if v is not None and v not in out["shipping_rate"]:
                    out["shipping_rate"].append(v)
        vu = scalar(prop(o, "priceValidUntil"))
        if vu:
            out["valid_until"].append(str(vu))
        if cur:
            cur = str(cur).upper().strip()
            if cur not in out["currencies"]:
                out["currencies"].append(cur)
        first = price if price is not None else low
        for v in (price, low, high):
            if v is not None and v > 0 and v not in out["all"]:
                out["all"].append(v)
        if out["headline"] is None and first is not None and first > 0:
            out["headline"] = first
    return out
