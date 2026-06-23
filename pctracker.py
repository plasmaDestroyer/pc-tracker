#!/usr/bin/env python3
"""pc-tracker (Phase 1): collect IN PC-part prices into sqlite. Stdlib only."""
import argparse
import json
import sqlite3
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

DB = Path(__file__).with_name("prices.db")
UA = "Mozilla/5.0 (pc-tracker)"

# ponytail: sources hardcoded; move to a config file at source #2.
SOURCES = {
    "elitehubs": {"type": "shopify", "base": "https://elitehubs.com"},
}


@dataclass
class ProductPrice:
    retailer: str
    sku: str
    name: str
    price: float
    in_stock: bool
    url: str


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def shopify(retailer, base):
    """Yield ProductPrice from a Shopify store's public /products.json."""
    page = 1
    while True:
        data = _get(f"{base}/products.json?limit=250&page={page}")
        products = data.get("products", [])
        if not products:
            return
        for p in products:
            url = f"{base}/products/{p.get('handle', '')}"
            for v in p.get("variants", []):
                yield ProductPrice(
                    retailer=retailer,
                    sku=str(v.get("sku") or v.get("id")),
                    name=f"{p.get('title', '')} {v.get('title', '')}".strip(),
                    price=float(v.get("price") or 0),
                    in_stock=bool(v.get("available")),
                    url=url,
                )
        page += 1


COLLECTORS = {"shopify": shopify}


def db():
    con = sqlite3.connect(DB)
    con.execute(
        "CREATE TABLE IF NOT EXISTS price("
        "ts TEXT, retailer TEXT, sku TEXT, name TEXT, "
        "price REAL, in_stock INTEGER, url TEXT)"
    )
    return con


def collect(only=None):
    ts = datetime.now(timezone.utc).isoformat()
    con, n = db(), 0
    for name, cfg in SOURCES.items():
        if only and name != only:
            continue
        for pp in COLLECTORS[cfg["type"]](name, cfg["base"]):
            con.execute(
                "INSERT INTO price VALUES(?,?,?,?,?,?,?)",
                (ts, pp.retailer, pp.sku, pp.name, pp.price, int(pp.in_stock), pp.url),
            )
            n += 1
    con.commit()
    con.close()
    print(f"{n} prices @ {ts}")


# --- self-check (no network) ---
_SAMPLE = {"products": [{"title": "RTX 5080", "handle": "rtx-5080", "variants": [
    {"id": 1, "sku": "GPU1", "title": "Default", "price": "125000.00", "available": True}]}]}


def selftest():
    global _get
    orig, _get = _get, lambda url: _SAMPLE if "page=1" in url else {"products": []}
    try:
        out = list(shopify("x", "https://b"))
    finally:
        _get = orig
    assert len(out) == 1, out
    pp = out[0]
    assert pp.price == 125000.0 and pp.in_stock, pp
    assert pp.sku == "GPU1" and pp.url == "https://b/products/rtx-5080", pp
    print("ok")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("collect")
    c.add_argument("--source")
    sub.add_parser("selftest")
    a = ap.parse_args()
    {"collect": lambda: collect(a.source), "selftest": selftest}[a.cmd]()


if __name__ == "__main__":
    main()
