"""Offline self-checks (no network). Patches core._get; uses in-memory SQLite."""
import html
import sqlite3

from . import analytics, catalog, core
from .adapters.shopify import shopify
from .adapters.woocommerce import woocommerce
from .builds import match_part
from .db import _DDL
from .report import _safe_url

_SAMPLE = {"products": [{"title": "RTX 5080", "handle": "rtx-5080", "variants": [
    {"id": 1, "sku": "GPU1", "title": "Default", "price": "125000.00", "available": True}]}]}


def _mem():
    con = sqlite3.connect(":memory:")
    con.executescript(_DDL)
    return con


def _test_adapters():
    orig, core._get = core._get, lambda url: _SAMPLE if url.endswith("page=1") else {"products": []}
    try:
        out = list(shopify("x", "https://b"))
    finally:
        core._get = orig
    assert len(out) == 1, out
    pp = out[0]
    assert pp.price == 125000.0 and pp.in_stock, pp
    assert pp.sku == "GPU1" and pp.url == "https://b/products/rtx-5080", pp

    woo = [{"id": 7, "sku": "CPU9", "name": "AMD Ryzen 9 9900X",
            "permalink": "https://w/p", "is_in_stock": True,
            "prices": {"price": "4297500", "currency_minor_unit": 2}}]
    orig, core._get = core._get, lambda url: woo if url.endswith("page=1") else []
    try:
        wout = list(woocommerce("r", "https://w"))
    finally:
        core._get = orig
    assert len(wout) == 1 and wout[0].price == 42975.0, wout
    assert wout[0].in_stock and wout[0].sku == "CPU9", wout


def _test_security():
    assert _safe_url("javascript:alert(1)") == "#", "bad url scheme allowed"
    assert _safe_url("https://x") == "https://x"
    assert html.escape("<script>") == "&lt;script&gt;"


def _test_match_part():
    con = _mem()
    con.executemany("INSERT INTO price VALUES(?,?,?,?,?,?,?)", [
        ("T", "r", "a", "RTX 5080 cheap", 100, 1, "u"),
        ("T", "r", "b", "RTX 5080 cheaper oos", 50, 0, "u"),     # oos
        ("T", "r", "c", "Custom PC Build RTX 5080", 40, 1, "u"),  # 'build' excluded
        ("T", "r", "d", "RTX 5080 Ti", 90, 1, "u"),              # 'ti' excluded
        ("OLD", "r", "e", "RTX 5080 old", 10, 1, "u"),           # wrong ts
    ])
    m = match_part(con, "T", {"all": ["5080"], "not": ["ti", "build"]})
    assert m and m[1] == 100 and m[3] == "a", m


def _test_catalog_match():
    rules = catalog.load_seed()
    r, conf = catalog.best_match("MSI GeForce RTX 5080 Gaming Trio 16GB", rules)
    assert r and r["name"] == "GeForce RTX 5080", r
    assert 0 < conf <= 1, conf
    r2, _ = catalog.best_match("GeForce RTX 5070 Ti Gaming", rules)
    assert r2 is None, "5070 Ti must not match the 5070 (not-keyword)"
    r3, _ = catalog.best_match("Some random keyboard", rules)
    assert r3 is None, r3


def _test_catalog_and_analytics():
    con = _mem()
    # Two days of prices across retailers for one tracked product + one untracked item.
    rows = [
        ("2026-06-20T00:00", "primeabgb", "s1", "MSI RTX 5080 Gaming Trio", 130000, 1, "u1"),
        ("2026-06-20T00:00", "pcstudio", "s2", "Gigabyte RTX 5080 Eagle", 128000, 1, "u2"),
        ("2026-06-21T00:00", "primeabgb", "s1", "MSI RTX 5080 Gaming Trio", 122000, 1, "u1"),
        ("2026-06-21T00:00", "elitehubs", "s3", "Logitech Mouse", 1500, 1, "u3"),  # untracked
    ]
    con.executemany("INSERT INTO price VALUES(?,?,?,?,?,?,?)", rows)
    stats = catalog.refresh(con)
    assert stats["price_points"] == 3, stats         # 3 of 4 rows map to a product
    assert stats["matched"] >= 1, stats
    pid = con.execute("SELECT id FROM products WHERE name='GeForce RTX 5080'").fetchone()[0]
    m = analytics.metrics(con, pid)
    assert m["current"] == 122000 and m["all_time_low"] == 122000, m  # day20 min=128k, day21=122k
    assert m["n_days"] == 2, m


def selftest():
    _test_adapters()
    _test_security()
    _test_match_part()
    _test_catalog_match()
    _test_catalog_and_analytics()
    print("ok")
