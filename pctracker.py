#!/usr/bin/env python3
"""pc-tracker (Phase 1): collect IN PC-part prices into sqlite. Stdlib only."""
import argparse
import html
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
    "primeabgb": {"type": "woocommerce", "base": "https://www.primeabgb.com"},
    "pcstudio": {"type": "woocommerce", "base": "https://www.pcstudio.in"},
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


def woocommerce(retailer, base):
    """Yield ProductPrice from a WooCommerce Store API (/wp-json/wc/store/v1)."""
    page = 1
    while True:
        data = _get(f"{base}/wp-json/wc/store/v1/products?per_page=100&page={page}")
        if not data:
            return
        for p in data:
            pr = p.get("prices") or {}
            raw = str(pr.get("price") or "0")
            price = int(raw) / (10 ** pr.get("currency_minor_unit", 2)) if raw.isdigit() else 0.0
            yield ProductPrice(
                retailer=retailer,
                sku=str(p.get("sku") or p.get("id")),
                name=p.get("name", ""),
                price=price,
                in_stock=bool(p.get("is_in_stock")),
                url=p.get("permalink", ""),
            )
        page += 1


COLLECTORS = {"shopify": shopify, "woocommerce": woocommerce}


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


def _eval_build(con, ts, b):
    """-> (total, target, status, picks, missing) for build `b` at price `ts`."""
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
    status = "INCOMPLETE" if missing else ("BUY" if target and total <= target else "WAIT")
    return total, target, status, picks, missing


def snapshot():
    con = db()
    ts = con.execute("SELECT max(ts) FROM price").fetchone()[0]
    if not ts:
        print("no prices yet; run collect")
        return
    snap = datetime.now(timezone.utc).isoformat()
    for name, b in load_builds().items():
        total, target, status, picks, missing = _eval_build(con, ts, b)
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


def _spark(vals, w=240, h=40):
    if len(vals) < 2:
        return ""
    lo, hi = min(vals), max(vals)
    rng = hi - lo or 1
    pts = " ".join(f"{i / (len(vals) - 1) * w:.0f},{h - (v - lo) / rng * h:.0f}"
                   for i, v in enumerate(vals))
    return (f'<svg width="{w}" height="{h}"><polyline fill="none" stroke="#2b8" '
            f'stroke-width="2" points="{pts}"/></svg>')


def _safe_url(u):
    return u if str(u).startswith(("http://", "https://")) else "#"


def report(path="report.html"):
    con = db()
    ts = con.execute("SELECT max(ts) FROM price").fetchone()[0]
    if not ts:
        print("no prices yet; run collect")
        return
    color = {"BUY": "#2b8a3e", "WAIT": "#e8a317", "INCOMPLETE": "#888"}
    cards = []
    for name, b in load_builds().items():
        total, target, status, picks, missing = _eval_build(con, ts, b)
        hist = [r[0] for r in con.execute(
            "SELECT total FROM build_snapshot WHERE build=? ORDER BY ts", (name,))]
        low = min(hist + [total])
        rows = "".join(
            f"<tr><td>{html.escape(k)}</td><td>₹{p['price']:,.0f}</td>"
            f"<td>{html.escape(p['retailer'])}</td>"
            f'<td><a href="{html.escape(_safe_url(p["url"]), quote=True)}">'
            f"{html.escape(p['name'][:70])}</a></td></tr>"
            for k, p in picks.items())
        rows += "".join(
            f"<tr><td>{html.escape(k)}</td><td colspan=3>— no match</td></tr>" for k in missing)
        tgt = f"₹{target:,.0f}" if target else "—"
        cards.append(
            f'<div class=card><h2>{html.escape(name)} '
            f'<span class=badge style="background:{color[status]}">'
            f'{status}</span></h2><p class=big>₹{total:,.0f} <small>/ target {tgt} · '
            f'cheapest ever ₹{low:,.0f}</small></p>{_spark(hist)}<table>{rows}</table></div>')
    doc = (
        '<!doctype html><meta charset=utf-8><title>pc-tracker</title><style>'
        'body{font:15px system-ui;max-width:820px;margin:2rem auto;background:#111;color:#eee}'
        '.card{background:#1c1c1c;padding:1rem 1.4rem;border-radius:10px;margin:1rem 0}'
        '.badge{font-size:.7em;padding:.15em .6em;border-radius:6px;color:#fff;vertical-align:middle}'
        '.big{font-size:1.8em;margin:.2em 0}small{color:#999;font-size:.5em}'
        'table{width:100%;border-collapse:collapse;margin-top:.6rem;font-size:.9em}'
        'td{padding:.3em .4em;border-top:1px solid #333}a{color:#7ab7ff;text-decoration:none}'
        f'</style><h1>pc-tracker</h1><p>latest prices: {ts[:16]}</p>{"".join(cards)}')
    Path(path).write_text(doc, encoding="utf-8")
    con.close()
    print(f"wrote {path}")


# --- self-check (no network) ---
_SAMPLE = {"products": [{"title": "RTX 5080", "handle": "rtx-5080", "variants": [
    {"id": 1, "sku": "GPU1", "title": "Default", "price": "125000.00", "available": True}]}]}


def selftest():
    global _get
    orig, _get = _get, lambda url: _SAMPLE if url.endswith("page=1") else {"products": []}
    try:
        out = list(shopify("x", "https://b"))
    finally:
        _get = orig
    assert len(out) == 1, out
    pp = out[0]
    assert pp.price == 125000.0 and pp.in_stock, pp
    assert pp.sku == "GPU1" and pp.url == "https://b/products/rtx-5080", pp

    woo = [{"id": 7, "sku": "CPU9", "name": "AMD Ryzen 9 9900X",
            "permalink": "https://w/p", "is_in_stock": True,
            "prices": {"price": "4297500", "currency_minor_unit": 2}}]
    orig, _get = _get, lambda url: woo if url.endswith("page=1") else []
    try:
        wout = list(woocommerce("r", "https://w"))
    finally:
        _get = orig
    assert len(wout) == 1 and wout[0].price == 42975.0, wout
    assert wout[0].in_stock and wout[0].sku == "CPU9", wout
    assert _safe_url("javascript:alert(1)") == "#", "bad url scheme allowed"
    assert _safe_url("https://x") == "https://x"
    assert html.escape("<script>") == "&lt;script&gt;"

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
    sub.add_parser("report")
    sub.add_parser("selftest")
    a = ap.parse_args()
    {"collect": lambda: collect(a.source),
     "snapshot": snapshot,
     "report": report,
     "selftest": selftest}[a.cmd]()


if __name__ == "__main__":
    main()
