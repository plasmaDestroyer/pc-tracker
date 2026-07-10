"""Targeted price fetch for marketplaces (Amazon.in, Flipkart) — one exact product URL at
a time, NOT a category crawl. Fetching known product pages (vs. crawling) is far lighter on
bot-protection. Used by pctracker/laptops.py for whole-unit laptop price-tracking.

Ladder (lazy, stdlib first): fetch the page with urllib and read the price from the page's
JSON-LD / embedded price markup. Only if that comes back blocked/empty do we fall back to
driving a real browser via Playwright (optional `pip install pc-tracker[browser]`)."""
import json
import re
import urllib.error
import urllib.request

from ..core import ProductPrice

_UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
       "Chrome/124.0.0.0 Safari/537.36")


def _to_float(s):
    try:
        return float(re.sub(r"[^\d.]", "", str(s)) or 0)
    except ValueError:
        return 0.0


def _extract_price(page):
    """Pull (price, in_stock) from page HTML. -> (float, bool); price 0.0 if not found."""
    # 1) schema.org Product JSON-LD (Flipkart + many Amazon pages embed offers.price).
    for m in re.finditer(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', page, re.S | re.I):
        try:
            data = json.loads(m.group(1).strip())
        except (ValueError, TypeError):
            continue
        for obj in (data if isinstance(data, list) else [data]):
            offers = obj.get("offers") if isinstance(obj, dict) else None
            if isinstance(offers, list):
                offers = offers[0] if offers else None
            if isinstance(offers, dict) and offers.get("price"):
                price = _to_float(offers["price"])
                avail = str(offers.get("availability", "")).lower()
                if price:
                    return price, not any(x in avail for x in ("outofstock", "soldout", "discontinued"))
    # 2) Amazon price block.
    m = re.search(r'a-price-whole[^>]*>\s*([\d,]+)', page)
    if m:
        return _to_float(m.group(1)), True
    # 3) generic embedded "price": 12345 (Flipkart client state, etc.).
    m = re.search(r'"(?:price|finalPrice|sellingPrice)"\s*:\s*"?([\d,]+(?:\.\d+)?)"?', page)
    if m:
        return _to_float(m.group(1)), True
    return 0.0, False


def _sku_from_url(retailer, url):
    if retailer == "amazon":
        m = re.search(r'/(?:dp|gp/product)/([A-Z0-9]{10})', url)
    elif retailer == "flipkart":
        m = re.search(r'[?&]pid=([A-Za-z0-9]+)', url)
    else:
        m = None
    return m.group(1) if m else url[:64]


def _get_html(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": _UA, "Accept-Language": "en-IN,en;q=0.9"})
    try:  # ponytail: no per-host throttle — laptop fetches are a handful, run occasionally.
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read().decode("utf-8", "replace")
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError):
        return None


def _browser_html(url, timeout=45000):
    """Playwright fallback for JS-rendered/bot-walled pages. Returns None if unavailable."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(headless=True)
            pg = b.new_page(user_agent=_UA)
            pg.goto(url, timeout=timeout, wait_until="domcontentloaded")
            html = pg.content()
            b.close()
            return html
    except Exception:  # noqa: BLE001 — any driver/nav failure -> treat as "no data"
        return None


def fetch_price(retailer, url, name, get=_get_html, browser=_browser_html):
    """Fetch one product URL -> ProductPrice, or None if no price found (blocked/OOS/missing).

    `name` is the canonical tracked name (so catalog matching resolves it). `get`/`browser`
    are injectable for offline testing."""
    page = get(url)
    price, in_stock = _extract_price(page) if page else (0.0, False)
    if not price:  # stdlib blocked or price is client-rendered -> try a real browser
        page = browser(url)
        if page:
            price, in_stock = _extract_price(page)
    if not price:
        return None
    return ProductPrice(retailer=retailer, sku=_sku_from_url(retailer, url),
                        name=name, price=price, in_stock=in_stock, url=url)
