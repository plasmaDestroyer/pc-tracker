#!/usr/bin/env python3
"""pc-tracker (Phase 1): collect IN PC-part prices into sqlite. Stdlib only."""
import argparse
import json
import sqlite3
import tomllib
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
            title = p.get("title", "")
            for v in p.get("variants", []):
                vt = v.get("title", "")
                yield ProductPrice(
                    retailer=retailer,
                    sku=str(v.get("sku") or v.get("id")),
                    name=title if vt in ("", "Default Title") else f"{title} {vt}",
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
    con.execute(
        "CREATE TABLE IF NOT EXISTS build_snapshot("
        "ts TEXT, build TEXT, total REAL, target REAL, status TEXT, detail TEXT)"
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


def load_builds():
    with open(Path(__file__).with_name("builds.toml"), "rb") as f:
        return tomllib.load(f)["builds"]


def match_part(con, ts, spec):
    """Cheapest in-stock listing at `ts` matching spec. -> (name,price,retailer,sku,url) or None."""
    where, params = ["ts=?", "in_stock=1", "price>0"], [ts]
    for kw in spec.get("all", []):
        where.append("lower(name) LIKE ?")
        params.append(f"%{kw.lower()}%")
    for nk in spec.get("not", []):
        where.append("lower(name) NOT LIKE ?")
        params.append(f"%{nk.lower()}%")
    sql = ("SELECT name,price,retailer,sku,url FROM price WHERE "
           + " AND ".join(where) + " ORDER BY price ASC LIMIT 1")
    return con.execute(sql, params).fetchone()


def snapshot():
    con = db()
    ts = con.execute("SELECT max(ts) FROM price").fetchone()[0]
    if not ts:
        print("no prices yet; run collect")
        return
    snap = datetime.now(timezone.utc).isoformat()
    for name, b in load_builds().items():
        picks, total, missing = {}, 0.0, []
        for part, spec in b["parts"].items():
            row = match_part(con, ts, spec)
            if not row:
                missing.append(part)
                continue
            picks[part] = {"name": row[0], "price": row[1], "retailer": row[2],
                           "sku": row[3], "url": row[4]}
            total += row[1]
        target = b.get("target")
        status = "INCOMPLETE" if missing else (
            "BUY" if target and total <= target else "WAIT")
        con.execute("INSERT INTO build_snapshot VALUES(?,?,?,?,?,?)",
                    (snap, name, total, target, status,
                     json.dumps({"picks": picks, "missing": missing})))
        tgt = f"{target:,.0f}" if target else "-"
        print(f"\n{name}: ₹{total:,.0f} / target ₹{tgt}  {status}")
        for part, p in picks.items():
            print(f"  {part:4} ₹{p['price']:>9,.0f}  {p['name'][:60]}")
        for part in missing:
            print(f"  {part:4} -- no match")
    con.commit()
    con.close()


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

    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE price(ts,retailer,sku,name,price,in_stock,url)")
    con.executemany("INSERT INTO price VALUES(?,?,?,?,?,?,?)", [
        ("T", "r", "a", "RTX 5080 cheap", 100, 1, "u"),
        ("T", "r", "b", "RTX 5080 cheaper oos", 50, 0, "u"),     # oos
        ("T", "r", "c", "Custom PC Build RTX 5080", 40, 1, "u"),  # 'build' excluded
        ("T", "r", "d", "RTX 5080 Ti", 90, 1, "u"),              # 'ti' excluded
        ("OLD", "r", "e", "RTX 5080 old", 10, 1, "u"),           # wrong ts
    ])
    m = match_part(con, "T", {"all": ["5080"], "not": ["ti", "build"]})
    assert m and m[1] == 100 and m[3] == "a", m
    print("ok")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("collect")
    c.add_argument("--source")
    sub.add_parser("snapshot")
    sub.add_parser("selftest")
    a = ap.parse_args()
    {"collect": lambda: collect(a.source),
     "snapshot": snapshot,
     "selftest": selftest}[a.cmd]()


if __name__ == "__main__":
    main()
