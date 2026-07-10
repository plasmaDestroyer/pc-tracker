"""Offline self-checks (no network). Patches core._get; uses in-memory SQLite."""
import html
import sqlite3

import urllib.error

from datetime import date

from . import alerts, analytics, catalog, compat, core, net, solver
from .adapters.shopify import shopify
from .adapters.woocommerce import woocommerce
from .builds import match_any, match_part
from .db import _DDL
from . import report as report_mod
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
    # `any` OR-list: picks cheapest in-stock across acceptable models (one OOS is fine)
    con.executemany("INSERT INTO price VALUES(?,?,?,?,?,?,?)", [
        ("T", "r", "p1", "Corsair RM650e PSU", 9000, 0, "u"),   # preferred but OOS
        ("T", "r", "p2", "MSI MAG A750GL PSU", 8200, 1, "u"),   # in stock
    ])
    a = match_any(con, "T", {"any": [{"all": ["rm650e"]}, {"all": ["mag a750"]}]})
    assert a and a[1] == 8200 and a[3] == "p2", a


def _test_catalog_match():
    rules = catalog.load_seed()
    r, conf = catalog.best_match("MSI GeForce RTX 5080 Gaming Trio 16GB", rules)
    assert r and r["name"] == "GeForce RTX 5080", r
    assert 0 < conf <= 1, conf
    # 5070 Ti maps to its own product, never to the plain 5070 (5070's not-keyword)
    r2, _ = catalog.best_match("Gigabyte GeForce RTX 5070 Ti Gaming OC", rules)
    assert r2 and r2["name"] == "GeForce RTX 5070 Ti", r2
    r2b, _ = catalog.best_match("Zotac GeForce RTX 5070 Twin 12GB", rules)
    assert r2b and r2b["name"] == "GeForce RTX 5070", r2b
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


def _test_compat():
    # socket mismatch is caught; matching sockets + right DDR pass
    bad = {"cpu": {"socket": "AM5", "ddr": "DDR5"}, "mb": {"socket": "LGA1700"}}
    assert any("socket" in v for v in compat.violations(bad)), bad
    ok = {"cpu": {"socket": "AM5", "ddr": "DDR5", "tdp": 120},
          "mb": {"socket": "AM5", "ddr": "DDR5", "form": "atx"},
          "ram": {"ddr": "DDR5"}, "case": {"form": "atx", "gpu_max_mm": 360},
          "gpu": {"length_mm": 330, "tdp": 360}, "psu": {"watt": 850}}
    assert compat.violations(ok) == [], compat.violations(ok)
    # PSU too small for CPU+GPU draw (480W * 1.5 = 720 > 600)
    weak = dict(ok, psu={"watt": 600})
    assert any("PSU" in v for v in compat.violations(weak)), compat.violations(weak)
    # GPU longer than the case clearance
    tight = dict(ok, gpu={"length_mm": 400, "tdp": 360}, case={"form": "atx", "gpu_max_mm": 330})
    assert any("GPU" in v for v in compat.violations(tight)), compat.violations(tight)


def _test_solver():
    con = _mem()
    con.execute("INSERT INTO retailers(id,name,base_url,trust_score) VALUES(1,'r','u',50)")
    # two CPUs (one cheaper but wrong socket vs the MB), one MB, one RAM
    prods = [
        (1, "CPU-cheap-wrong", "cpu", '{"socket":"LGA1700","ddr":"DDR5"}'),
        (2, "CPU-am5", "cpu", '{"socket":"AM5","ddr":"DDR5"}'),
        (3, "MB-am5", "mb", '{"socket":"AM5","ddr":"DDR5"}'),
        (4, "RAM-ddr5", "ram", '{"ddr":"DDR5"}'),
    ]
    con.executemany("INSERT INTO products(id,name,category,specs_json) VALUES(?,?,?,?)", prods)
    pp = [(1, 1, 9000, 1, "2026-06-24"), (2, 1, 12000, 1, "2026-06-24"),
          (3, 1, 15000, 1, "2026-06-24"), (4, 1, 5000, 1, "2026-06-24")]
    con.executemany("INSERT INTO price_points(product_id,retailer_id,price,in_stock,ts) "
                    "VALUES(?,?,?,?,?)", pp)
    classes = {
        "cpu-any": {"category": "cpu", "products": ["CPU-cheap-wrong", "CPU-am5"]},
        "mb-am5": {"category": "mb", "products": ["MB-am5"]},
        "ram": {"category": "ram", "products": ["RAM-ddr5"]},
    }
    build = {"target": 40000, "parts": {
        "cpu": {"class": "cpu-any"}, "mb": {"class": "mb-am5"}, "ram": {"class": "ram"}}}
    r = solver.solve(con, build, classes)
    # cheaper CPU is socket-incompatible with the AM5 board -> solver must pick CPU-am5
    assert r["picks"]["cpu"]["name"] == "CPU-am5", r["picks"]
    assert r["total"] == 12000 + 15000 + 5000 == 32000, r["total"]
    assert r["status"] == "BUY", r


def _test_net_retry():
    # transient failures: retry with exponential backoff, then succeed
    net._last.clear()
    calls, slept = [], []
    def flaky(url, timeout):
        calls.append(url)
        if len(calls) < 3:
            raise urllib.error.URLError("temporary")
        return {"ok": True}
    out = net.get_json("https://h/x", fetch=flaky, sleep=slept.append, now=lambda: 0)
    assert out == {"ok": True} and len(calls) == 3, (out, calls)
    assert slept[-2:] == [1, 2], slept  # backoff 2**0, 2**1 (plus a 0 throttle wait)

    # policy denials (403 / tunnel) are NOT retried
    net._last.clear()
    n = []
    def denied(url, timeout):
        n.append(1)
        raise urllib.error.URLError("Tunnel connection failed: 403 Forbidden")
    try:
        net.get_json("https://h/y", fetch=denied, sleep=lambda s: None, now=lambda: 0)
        assert False, "should have raised"
    except urllib.error.URLError:
        pass
    assert len(n) == 1, f"policy denial retried {len(n)}x"


def _m(current, ma30, atl, z=0.0):
    return {"current": current, "ma7": ma30, "ma30": ma30, "mean": ma30,
            "all_time_low": atl, "z_score": z}


def _test_solver_alts():
    con = _mem()
    con.execute("INSERT INTO retailers(id,name,base_url,trust_score) VALUES(1,'r','u',50)")
    con.executemany("INSERT INTO products(id,name,category,specs_json) VALUES(?,?,?,?)",
                    [(1, "GPU-hi", "gpu", "{}"), (2, "GPU-lo", "gpu", "{}")])
    con.executemany("INSERT INTO price_points(product_id,retailer_id,price,in_stock,ts) "
                    "VALUES(?,?,?,?,?)", [(1, 1, 100, 1, "2026-06-24"), (2, 1, 40, 1, "2026-06-24")])
    classes = {"g-hi": {"category": "gpu", "products": ["GPU-hi"]},
               "g-lo": {"category": "gpu", "products": ["GPU-lo"]}}
    part = {"class": "g-hi", "alts": ["g-lo"]}
    # primary within budget -> keep primary, no downgrade
    r = solver.solve(con, {"target": 150, "parts": {"gpu": part}}, classes)
    assert r["picks"]["gpu"]["name"] == "GPU-hi" and not r["downgraded"], r
    # primary over budget -> downgrade to cheaper alt
    r2 = solver.solve(con, {"target": 50, "parts": {"gpu": part}}, classes)
    assert r2["picks"]["gpu"]["name"] == "GPU-lo" and "gpu" in r2["downgraded"], r2
    # no target -> TRACK, keep primary, never downgrade
    r3 = solver.solve(con, {"parts": {"gpu": part}}, classes)
    assert r3["status"] == "TRACK" and r3["picks"]["gpu"]["name"] == "GPU-hi", r3
    assert not r3["downgraded"], r3


def _test_alert_heuristics():
    assert alerts.classify(_m(100, 120, 100))[0] == "BUY", "at all-time low -> BUY"
    assert alerts.classify(_m(80, 100, 70))[0] == "BUY", "20% below avg -> BUY"
    assert alerts.classify(_m(130, 100, 70))[0] == "WAIT", "30% above avg -> WAIT"
    assert alerts.classify(_m(101, 100, 70, z=2.0))[0] == "WAIT", "high z -> WAIT"
    assert alerts.classify(_m(100, 100, 70))[0] is None, "neutral -> no alert"


def _test_alert_dedup():
    con = _mem()
    today = date(2026, 6, 24)
    a = {"item_type": "product", "item_id": "RTX 5080", "type": "BUY", "price": 90000}
    assert alerts.should_send(con, a, today), "first time -> send"
    alerts._record(con, a, today)
    assert not alerts.should_send(con, a, today), "same day, same price -> suppress"
    assert alerts.should_send(con, dict(a, price=85000), today), "better BUY price -> send"
    assert alerts.should_send(con, dict(a, type="WAIT"), today), "signal flipped -> send"
    later = date(2026, 7, 1)
    assert alerts.should_send(con, a, later), "after cooldown -> send"


def _test_telegram_plain():
    # regression: send plain text, never parse_mode (names contain _ * [ ] -> Markdown 400)
    captured = {}

    class _Resp:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def fake(req, timeout=0):
        captured["data"] = req.data.decode()
        return _Resp()

    orig, alerts.urllib.request.urlopen = alerts.urllib.request.urlopen, fake
    try:
        ok = alerts.send_telegram("G.Skill Ripjaws_S5 *RGB* [kit]", "TOK", "CHAT")
    finally:
        alerts.urllib.request.urlopen = orig
    assert ok, "send_telegram should report success on 200"
    assert "parse_mode" not in captured["data"], captured
    assert "chat_id=CHAT" in captured["data"], captured


def _test_report_sections():
    con = _mem()
    con.execute("INSERT INTO products(id,name,category,specs_json) VALUES(1,'RTX 5080','gpu','{}')")
    con.executemany("INSERT INTO price_points(product_id,retailer_id,price,in_stock,ts) "
                    "VALUES(?,?,?,?,?)",
                    [(1, 1, 130000, 1, "2026-06-23"), (1, 1, 120000, 1, "2026-06-24")])
    prods = report_mod._products(con)
    mcache = {p["id"]: analytics.metrics(con, p["id"]) for p in prods.values()}
    mv = report_mod._movement(con, prods, mcache)
    assert "RTX 5080" in mv and "<svg" in mv, mv[:200]
    # alerts log escapes untrusted item ids
    con.execute("INSERT INTO alerts VALUES('product','<b>x','BUY',1.0,'2026-06-24')")
    assert "&lt;b&gt;x" in report_mod._alerts(con), "alert item id not escaped"
    # buy links scheme-checked: javascript: url is dropped
    assert report_mod._link("javascript:alert(1)", "x") == '<a href="#" target="_blank" rel="noopener">x</a>'


def _test_laptops():
    from . import laptops
    from .adapters import browser
    W = laptops.WEIGHTS
    assert laptops.fit_score({c: 5 for c in laptops.CRITERIA}) == 100, "all-5 -> 100"
    assert laptops.fit_score({}) == 0, "no scores -> 0"
    linux_only = round(100 * W["linux"] * 5 / (5 * sum(W.values())))
    value_only = round(100 * W["value"] * 5 / (5 * sum(W.values())))
    assert laptops.fit_score({"linux": 5}) == linux_only, laptops.fit_score({"linux": 5})
    assert laptops.fit_score({"value": 5}) == value_only, laptops.fit_score({"value": 5})
    assert linux_only > value_only, "linux must outweigh value (price ranked last)"
    assert laptops.fit_score({"linux": 9}) == linux_only, "sub-scores clamp at 5"
    # JSON-LD price extraction (offers.price + availability)
    ld = ('<script type="application/ld+json">'
          '{"@type":"Product","offers":{"price":"114990","availability":"http://schema.org/InStock"}}'
          '</script>')
    price, ok = browser._extract_price(ld)
    assert price == 114990.0 and ok, (price, ok)
    oos = ('<script type="application/ld+json">'
           '{"offers":{"price":"9999","availability":"OutOfStock"}}</script>')
    assert browser._extract_price(oos) == (9999.0, False), browser._extract_price(oos)
    assert browser._extract_price("<html>no price here</html>") == (0.0, False)
    # fetch_price wires it together with injected fetchers (no network)
    pp = browser.fetch_price("amazon", "https://www.amazon.in/dp/B0CXXXXXXX", "Test Laptop",
                             get=lambda u: ld, browser=lambda u: None)
    assert pp and pp.price == 114990.0 and pp.sku == "B0CXXXXXXX", pp
    # stdlib blocked -> browser fallback supplies the page
    pp2 = browser.fetch_price("flipkart", "https://www.flipkart.com/x?pid=ABC123", "Test",
                              get=lambda u: None, browser=lambda u: ld)
    assert pp2 and pp2.price == 114990.0 and pp2.sku == "ABC123", pp2


def _test_serve():
    from . import serve
    assert serve._status("/", True) == 200, "root with report -> 200"
    assert serve._status("/report.html", True) == 200
    assert serve._status("/", False) == 503, "no report -> 503"
    assert serve._status("/../prices.db", True) == 404, "only the report is served"
    assert serve._status("/anything-else", True) == 404


def _test_value():
    con = _mem()
    con.executemany("INSERT INTO products(id,name,category,specs_json) VALUES(?,?,?,?)", [
        (1, "GPU-A", "gpu", '{"perf": 100}'), (2, "RAM-X", "ram", '{"capacity_gb": 32}')])
    con.executemany("INSERT INTO price_points(product_id,retailer_id,price,in_stock,ts) "
                    "VALUES(?,?,?,?,?)", [(1, 1, 50000, 1, "2026-06-24"), (2, 1, 3200, 1, "2026-06-24")])
    t = {r["name"]: r for r in analytics.value_table(con)}
    assert t["GPU-A"]["basis"] == "₹/perf-pt" and t["GPU-A"]["per_unit"] == 500.0, t
    assert t["RAM-X"]["basis"] == "₹/GB" and t["RAM-X"]["per_unit"] == 100.0, t


def selftest():
    _test_net_retry()
    _test_adapters()
    _test_security()
    _test_match_part()
    _test_catalog_match()
    _test_catalog_and_analytics()
    _test_compat()
    _test_solver()
    _test_solver_alts()
    _test_alert_heuristics()
    _test_alert_dedup()
    _test_telegram_plain()
    _test_report_sections()
    _test_value()
    _test_laptops()
    _test_serve()
    print("ok")
