"""Stdlib HTML report (the always-available default; no dependencies).

A "build desk" dashboard: ticker, per-build title-block + buy-conviction + price-range
bar + full parts table (clickable buy links), best-value ranking, full per-part price
metrics, alerts log, retailers, and a glossary. Every untrusted retailer string is
html.escape'd and every URL scheme-checked (_safe_url) — XSS-safe. The optional
Streamlit/Plotly dashboard lives in dashboard/."""
import html
import json
import tomllib
from datetime import date, timedelta
from pathlib import Path

from . import analytics, catalog, classes, db
from .builds import eval_build, load_builds
from .core import ROOT

CALL = {"BUY": ("buy", "BUY"), "WAIT": ("wait", "WAIT"),
        "TRACK": ("hold", "HOLD"), "INCOMPLETE": ("wait", "INCOMPLETE")}


def _safe_url(u):
    return u if str(u).startswith(("http://", "https://")) else "#"


def _link(url, text):
    return f'<a href="{html.escape(_safe_url(url), quote=True)}" target="_blank" rel="noopener">{html.escape(text)}</a>'


def _spark(vals, w=80, h=20, stroke="#22D3EE"):
    if len(vals) < 2:
        return ""
    lo, hi = min(vals), max(vals)
    rng = hi - lo or 1
    pts = " ".join(f"{i / (len(vals) - 1) * w:.0f},{h - (v - lo) / rng * h:.0f}"
                   for i, v in enumerate(vals))
    return (f'<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}"><polyline fill="none" '
            f'stroke="{stroke}" stroke-width="1.6" points="{pts}"/></svg>')


def _pct(x):
    return f"{x:+.1f}%"


def _retailers(con):
    return {n: (b, t) for n, b, t in
            con.execute("SELECT name, base_url, trust_score FROM retailers")}


def _products(con):
    out = {}
    for pid, name, cat, sj in con.execute(
            "SELECT id, name, category, specs_json FROM products"):
        out[name] = {"id": pid, "cat": cat, "specs": json.loads(sj or "{}")}
    return out


def _slot_product(slot_cfg, cls, prods):
    """Canonical tracked product for a build slot (via its class) -> name or None."""
    for nm in cls.get(slot_cfg.get("class"), {}).get("products", []):
        if nm in prods:
            return nm
    return None


# ---------- ticker ----------

def _ticker(con, prods, mcache):
    items = []
    for name, p in prods.items():
        m = mcache.get(p["id"])
        if not m:
            continue
        d = m["trend_pct"]
        cls = "g" if d <= 0 else "l"
        arrow = "▼" if d <= 0 else "▲"
        short = html.escape(name[:18])
        items.append(f'<span><b>{short}</b>₹{m["current"]:,.0f} '
                     f'<em class="{cls}">{arrow}{abs(d):.1f}%</em></span>')
    if not items:
        return ""
    tape = "".join(items * 2)  # duplicate for seamless scroll
    return f'<div class="tickerbar"><div class="tick mono">{tape}</div></div>'


# ---------- build card ----------

def _conviction(pos, n_low):
    return max(0, min(8, round((1 - pos) * 4) + min(4, n_low)))


def _reason(pos, n_low, low):
    where = ("near its floor" if pos < 0.34 else
             "mid-range" if pos < 0.67 else "near the top")
    bits = [f"Priced <b>{where}</b> of its recorded range (floor <b>₹{low:,.0f}</b>)."]
    if n_low:
        bits.append(f"<b>{n_low}</b> part(s) at all-time lows — partial buys worth it now.")
    return " ".join(bits)


def _build_card(con, ts, name, b, prods, cls, ret, mcache, today):
    total, target, status, picks, missing = eval_build(con, ts, b)
    call_cls, call_txt = CALL.get(status, ("hold", status))

    rows = con.execute(
        "SELECT substr(ts,1,10), total FROM build_snapshot WHERE build=? ORDER BY ts",
        (name,)).fetchall()
    hist = [t for _, t in rows] + [total]
    low, high = min(hist), max(hist)
    pos = (total - low) / (high - low) if high > low else 0.0
    cut = (today - timedelta(days=30)).isoformat()
    last30 = [t for d, t in rows if d >= cut] or [total]
    avg30 = sum(last30) / len(last30)
    dvs = (total - avg30) / avg30 * 100 if avg30 else 0.0

    # parts
    n_low, prows = 0, []
    for slot, p in picks.items():
        price = p["price"]
        share = price / total * 100 if total else 0
        canon = _slot_product(b["parts"].get(slot, {}), cls, prods)
        m = mcache.get(prods[canon]["id"]) if canon else None
        d30 = vslow = spark = "—"
        atlow = False
        if m:
            if m["ma30"]:
                dd = (m["current"] - m["ma30"]) / m["ma30"] * 100
                d30 = f'<span class="{"g" if dd <= 0 else "l"}">{"▼" if dd<=0 else "▲"}{abs(dd):.1f}</span>'
            atl = m["all_time_low"]
            atlow = price <= atl
            vslow = ('<span class="chip low">AT LOW</span>' if atlow
                     else f"+{(price - atl) / atl * 100:.1f}%" if atl else "—")
            series = [v for _, v in analytics.daily_series(con, prods[canon]["id"])]
            spark = _spark(series, stroke="#34D399" if (m["trend_pct"] <= 0) else "#FB7185")
        n_low += atlow
        b_url, trust = ret.get(p["retailer"], ("", "—"))
        prows.append(
            f'<tr><td class="slot">{html.escape(slot.upper())}</td>'
            f'<td class="nm">{_link(p["url"], p["name"][:46] + " ↗")}'
            f'<small>{html.escape(str(p["sku"])[:22])}</small></td>'
            f'<td class="sup">{_link(b_url, p["retailer"])}'
            f'<span class="trust"> · trust {trust}</span></td>'
            f'<td>₹{price:,.0f}</td><td>{share:.0f}%</td>'
            f'<td>{d30}</td><td>{vslow}</td><td>{spark}</td></tr>')
    for slot in missing:
        prows.append(f'<tr><td class="slot">{html.escape(slot.upper())}</td>'
                     f'<td class="nm" colspan="7">— no in-stock match</td></tr>')

    conv = _conviction(pos, n_low)
    seg = "".join(f'<i class="on b"></i>' if i < conv else '<i></i>' for i in range(8))
    conv_word = "low" if conv <= 2 else "medium" if conv <= 5 else "high"
    dcls = "g" if dvs <= 0 else "l"
    tgt = (f'<div class="tb"><div class="k">target</div>'
           f'<div class="v px">₹{target:,.0f}</div></div>') if target else ""
    bspark = _spark(hist, w=120, h=22, stroke="#22D3EE")

    return (
        '<div class="pos"><div class="tblock">'
        f'<div class="tb"><div class="k">assembly</div><div class="v">{html.escape(name).upper()}</div></div>'
        f'<div class="tb"><div class="k">cheapest now</div><div class="v px">₹{total:,.0f}</div></div>'
        f'{tgt}'
        f'<div class="tb"><div class="k">verdict</div><div class="v"><span class="call {call_cls}">{call_txt}</span></div></div>'
        '</div><div class="posbody">'
        f'<p class="reason hold">{_reason(pos, n_low, low)}</p>'
        '<div class="conv"><div class="lbl"><span>buy conviction</span>'
        f'<span>{conv} / 8 · {conv_word}</span></div><div class="seg">{seg}</div></div>'
        '<div class="range"><div class="ax"></div>'
        f'<div class="now" data-l="now ₹{total:,.0f} · {pos*100:.0f}%" style="left:{pos*100:.0f}%"></div>'
        f'<span class="lo">low ₹{low:,.0f}</span><span class="hi">high ₹{high:,.0f}</span></div>'
        f'<div class="spark-line">total {bspark} <span class="{dcls}">{_pct(dvs)} vs 30-day avg</span> · cheapest ever ₹{low:,.0f}</div>'
        '<table class="ptbl"><tr><th>slot</th><th>component</th><th>supplier</th>'
        '<th>price</th><th>%build</th><th>Δ30d</th><th>vs low</th><th>30d</th></tr>'
        f'{"".join(prows)}</table></div></div>')


# ---------- value ----------

def _value(con, prods):
    rows = analytics.value_table(con)
    if not rows:
        return ""
    best = {}
    for r in rows:
        best.setdefault(r["category"], r["per_unit"])
    body = []
    for r in rows:
        sp = prods.get(r["name"], {}).get("specs", {})
        size = (f'{sp["perf"]} pts' if r["basis"].startswith("₹/perf") and sp.get("perf")
                else f'{sp["capacity_gb"]} GB' if sp.get("capacity_gb") else "—")
        tag = (f'<span class="best">★ best {r["category"].upper()} value</span>'
               if r["per_unit"] == best[r["category"]] else "")
        body.append(
            f'<tr><td>{html.escape(r["name"])}</td><td>₹{r["price"]:,.0f}</td>'
            f'<td>{size}</td><td>{r["basis"]}</td><td>{r["per_unit"]:,.1f}</td><td>{tag}</td></tr>')
    return ('<h1 class="section">Best value right now</h1>'
            '<p class="subnote">What you pay per unit of capability — lower is better. '
            'Perf scores are curated; refresh via the part-refresh guide.</p>'
            '<div class="card"><table class="tbl"><tr><th>component</th><th>price</th>'
            '<th>perf / size</th><th>basis</th><th>per-unit</th><th>verdict</th></tr>'
            f'{"".join(body)}</table></div>')


# ---------- price movement ----------

def _money(x):
    return f"₹{x:,.0f}" if x else "—"


def _movement(con, prods, mcache):
    body = []
    for name, p in sorted(prods.items(), key=lambda kv: (kv[1]["cat"], kv[0])):
        m = mcache.get(p["id"])
        if not m:
            continue
        z = m["z_score"]
        tr = m["trend_pct"]
        zc = "g" if z < 0 else "l" if z > 0 else ""
        tc = "g" if tr <= 0 else "l"
        series = [v for _, v in analytics.daily_series(con, p["id"])]
        body.append(
            f'<tr><td>{html.escape(name)}</td><td>₹{m["current"]:,.0f}</td>'
            f'<td>{_money(m["ma7"])}</td><td>{_money(m["ma30"])}</td><td>{_money(m["ma90"])}</td>'
            f'<td>₹{m["all_time_low"]:,.0f}</td><td class="{zc}">{z:+.1f}</td>'
            f'<td class="{tc}">{_pct(tr)}</td><td>{_spark(series, stroke="#34D399" if tr<=0 else "#FB7185")}</td></tr>')
    if not body:
        return ""
    return ('<h1 class="section">Price movement — every tracked part</h1>'
            '<p class="subnote"><b>z</b> = how unusual today\'s price is vs its own history '
            '(−ve = unusually cheap). Spark = recent days.</p>'
            '<div class="card"><table class="tbl"><tr><th>part</th><th>now</th><th>7d avg</th>'
            '<th>30d avg</th><th>90d avg</th><th>all-time low</th><th>z</th><th>trend</th><th>history</th></tr>'
            f'{"".join(body)}</table></div>')


# ---------- alerts + retailers ----------

def _alerts(con):
    rows = con.execute(
        "SELECT item_id, alert_type, price, last_sent FROM alerts "
        "ORDER BY last_sent DESC LIMIT 12").fetchall()
    if not rows:
        body = '<div class="a"><span class="at">No alerts yet.</span></div>'
    else:
        body = "".join(
            f'<div class="a"><span class="amk {at.lower() if at in ("BUY","WAIT") else "wait"}">{html.escape(at)}</span>'
            f'<span>{html.escape(name)} <span class="at">{html.escape(sent[:10])}</span></span>'
            f'<span class="ap {"g" if at == "BUY" else "l"}">₹{price:,.0f}</span></div>'
            for name, at, price, sent in rows)
    return f'<div class="card alist">{body}</div>'


def _retailer_cards(con, ret):
    cnt = dict(con.execute(
        "SELECT retailer, count(*) FROM price WHERE ts=(SELECT max(ts) FROM price) "
        "GROUP BY retailer"))
    cards = []
    for name, (url, trust) in sorted(ret.items(), key=lambda kv: -kv[1][1]):
        cards.append(
            f'<a class="rcard" href="{html.escape(_safe_url(url), quote=True)}" target="_blank" rel="noopener">'
            f'<b>{html.escape(name)} ↗</b><div class="s">trust {trust} · {cnt.get(name, 0):,}</div></a>')
    return f'<div class="card"><div class="rgrid">{"".join(cards)}</div></div>'


# ---------- KPI strip ----------

def _kpis(con, prods, ts):
    one = lambda q, *a: con.execute(q, a).fetchone()[0]
    return [
        (len(load_builds()), "builds tracked"),
        (one("SELECT count(*) FROM retailers"), "retailers"),
        (len(prods), "parts watched"),
        (one("SELECT count(*) FROM price WHERE ts=?", ts), "prices today"),
        (one("SELECT count(*) FROM listings WHERE product_id IS NOT NULL"), "matched listings"),
        (one("SELECT count(DISTINCT substr(ts,1,10)) FROM price"), "days history"),
    ]


_GLOSSARY = (
    '<h1 class="section">How to read this</h1><div class="card"><dl class="gloss">'
    '<dt>BUY / WAIT / TRACK</dt><dd>BUY = build under your target. WAIT = above it. '
    'TRACK = no target set, so judge by the range bar + part alerts.</dd>'
    '<dt>Buy conviction</dt><dd>0–8 from how low the build sits in its range plus how many '
    'parts are at all-time lows. Higher = better moment to buy.</dd>'
    '<dt>Range bar</dt><dd>Where today\'s total sits between cheapest-ever (low) and '
    'priciest-ever (high). Left = cheaper.</dd>'
    '<dt>₹/perf-pt &amp; ₹/GB</dt><dd>Price ÷ performance score (GPU/CPU) or capacity '
    '(RAM/SSD). Lower = more per rupee. ★ = best in class.</dd>'
    '<dt>z-score</dt><dd>How far today\'s price is from its own average, in standard '
    'deviations. −2 = remarkably cheap.</dd>'
    '<dt>vs low</dt><dd>How far above all-time-low you\'d pay now. "AT LOW" = cheapest ever.</dd>'
    '<dt>trust</dt><dd>Retailer reliability (0–100); price ties go to the more trusted store.</dd>'
    '</dl></div>')

_CSS = """
:root{--base:#0B1220;--panel:#111A2B;--panel2:#16223A;--border:#1E2B42;--text:#DDE6F2;
--muted:#7E8DA6;--dim:#56678A;--gain:#34D399;--loss:#FB7185;--accent:#6366F1;--accent2:#22D3EE;--amber:#E8B14B}
*{box-sizing:border-box}
body{margin:0;background:var(--base);color:var(--text);font-family:Inter,system-ui,sans-serif;line-height:1.5}
.mono{font-family:"IBM Plex Mono",monospace;font-variant-numeric:tabular-nums}
.wrap{max-width:1280px;margin:0 auto;padding:0 28px 90px}
a{color:var(--accent2);text-decoration:none}a:hover{text-decoration:underline}
.tickerbar{background:#070C16;border-bottom:1px solid var(--border);overflow:hidden;white-space:nowrap}
.tick{display:inline-block;padding:8px 0;animation:scroll 40s linear infinite}
@keyframes scroll{from{transform:translateX(0)}to{transform:translateX(-50%)}}
@media(prefers-reduced-motion:reduce){.tick{animation:none;white-space:normal;padding:8px 20px}}
.tick span{font-family:"IBM Plex Mono";font-size:12px;margin:0 20px;color:var(--muted)}
.tick b{color:var(--text);font-weight:600;margin-right:7px}.tick .g{color:var(--gain)}.tick .l{color:var(--loss)}
.hbar{display:flex;align-items:center;gap:14px;padding:20px 0 4px;flex-wrap:wrap}
.brand{font-family:Archivo;font-weight:800;font-size:21px}.brand b{color:var(--accent2)}
.tag{font-family:"IBM Plex Mono";font-size:10px;color:var(--dim);border:1px solid var(--border);padding:3px 7px;border-radius:5px;text-transform:uppercase;letter-spacing:.07em}
.hbar .meta{margin-left:auto;color:var(--muted);font-size:12px;text-align:right}
.stat-strip{display:flex;gap:22px;flex-wrap:wrap;margin:14px 0 4px;padding:14px 18px;background:var(--panel);border:1px solid var(--border);border-radius:12px}
.kpi .n{font-family:"IBM Plex Mono";font-weight:600;font-size:19px}.kpi .k{font-size:11px;color:var(--muted)}
.howto{font-size:12px;color:var(--muted);background:rgba(99,102,241,.07);border:1px solid rgba(99,102,241,.22);border-radius:9px;padding:9px 13px;margin:12px 0}.howto b{color:var(--text)}
h1.section{font-family:Archivo;font-weight:700;font-size:12px;letter-spacing:.14em;text-transform:uppercase;color:var(--dim);margin:34px 2px 6px}
.subnote{font-size:12px;color:var(--muted);margin:0 2px 12px}
.book{display:grid;grid-template-columns:1fr;gap:16px}
.pos{background:var(--panel);border:1px solid var(--border);border-radius:14px;overflow:hidden}
.posbody{padding:16px 18px;overflow-x:auto}
.tblock{display:grid;grid-template-columns:1.5fr 1fr 1fr 1fr;border-bottom:1px solid var(--border)}
.tb{padding:12px 15px;border-right:1px solid var(--border)}.tb:last-child{border-right:0}
.tb .k{font-family:"IBM Plex Mono";font-size:9.5px;letter-spacing:.09em;text-transform:uppercase;color:var(--dim);margin-bottom:3px}
.tb .v{font-family:Archivo;font-weight:700;font-size:16px}.tb .v.px{font-family:"IBM Plex Mono";font-size:19px}
.call{font-family:Archivo;font-weight:800;font-size:13px;letter-spacing:.06em}
.call.hold{color:var(--accent2)}.call.buy{color:var(--gain)}.call.wait{color:var(--amber)}
.reason{font-size:13px;margin:0 0 14px}.reason b{color:var(--text)}.reason.hold{color:var(--muted)}
.conv .lbl{display:flex;justify-content:space-between;font-size:11px;color:var(--muted);margin-bottom:6px}
.seg{display:flex;gap:3px}.seg i{flex:1;height:7px;border-radius:2px;background:#1c2942}
.seg i.on{background:var(--accent)}.seg i.on.b{background:var(--gain)}
.range{position:relative;height:34px;margin:16px 0 2px}
.range .ax{position:absolute;top:20px;left:0;right:0;height:6px;border-radius:4px;background:linear-gradient(90deg,#16324a,#1e3a55)}
.range .now{position:absolute;top:14px;width:3px;height:18px;background:var(--accent2);border-radius:2px;transform:translateX(-50%);box-shadow:0 0 0 3px var(--panel)}
.range .now::after{content:attr(data-l);position:absolute;top:-15px;left:50%;transform:translateX(-50%);font-family:"IBM Plex Mono";font-size:10px;color:var(--accent2);white-space:nowrap}
.range .lo,.range .hi{position:absolute;top:27px;font-family:"IBM Plex Mono";font-size:10px;color:var(--muted)}
.range .lo{left:0}.range .hi{right:0}
.spark-line{margin:8px 0 2px;color:var(--muted);font-family:"IBM Plex Mono";font-size:12px;display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.spark-line .g{color:var(--gain)}.spark-line .l{color:var(--loss)}
.ptbl{width:100%;border-collapse:collapse;font-size:12.5px;margin-top:14px}
.ptbl th{text-align:right;color:var(--dim);font-weight:600;font-size:9.5px;letter-spacing:.05em;text-transform:uppercase;padding:0 0 7px;border-bottom:1px solid var(--border)}
.ptbl th:first-child,.ptbl th:nth-child(2),.ptbl th:nth-child(3){text-align:left}
.ptbl td{padding:8px 0;border-bottom:1px dotted #1b2740;font-family:"IBM Plex Mono";text-align:right;white-space:nowrap}
.ptbl td.slot{font-family:Archivo;font-weight:700;font-size:10px;letter-spacing:.08em;color:var(--amber);text-align:left}
.ptbl td.nm{font-family:Inter;text-align:left;white-space:normal}.ptbl td.nm small{color:var(--muted);display:block;font-size:10.5px}
.ptbl td.sup{font-family:Inter;text-align:left}.trust{color:var(--dim);font-size:9px}
.g{color:var(--gain)}.l{color:var(--loss)}
.chip{font-family:"IBM Plex Mono";font-size:9.5px;padding:1px 5px;border-radius:3px}
.chip.low{background:rgba(52,211,153,.14);color:var(--gain)}
.card{background:var(--panel);border:1px solid var(--border);border-radius:13px;padding:6px 20px 14px}
.tbl{width:100%;border-collapse:collapse;font-size:12.5px}
.tbl th{text-align:right;color:var(--dim);font-weight:600;font-size:10px;letter-spacing:.05em;text-transform:uppercase;padding:13px 0 8px}
.tbl th:first-child{text-align:left}
.tbl td{padding:9px 0;border-top:1px solid #182338;font-family:"IBM Plex Mono";text-align:right;white-space:nowrap}
.tbl td:first-child{font-family:Inter;text-align:left}
.best{font-family:"IBM Plex Mono";font-size:9.5px;padding:2px 6px;border-radius:4px;background:rgba(52,211,153,.13);color:var(--gain)}
.cols{display:grid;grid-template-columns:1fr 1fr;gap:16px}@media(max-width:760px){.cols{grid-template-columns:1fr}}
.alist .a{display:flex;gap:11px;align-items:center;padding:9px 0;border-top:1px solid #182338;font-size:13px}
.alist .a:first-child{border-top:0}
.amk{font-family:Archivo;font-weight:700;font-size:10px;letter-spacing:.06em;padding:2px 7px;border-radius:4px}
.amk.buy{color:var(--gain);background:rgba(52,211,153,.13)}.amk.wait{color:var(--amber);background:rgba(232,177,75,.13)}
.alist .at{color:var(--muted);font-size:11.5px}.alist .ap{margin-left:auto;font-family:"IBM Plex Mono";font-size:12.5px}
.rgrid{display:flex;flex-wrap:wrap;gap:9px}
.rcard{display:inline-block;border:1px solid var(--border);border-radius:9px;padding:9px 13px;font-size:12px;background:var(--panel2);color:var(--text);text-decoration:none}
.rcard:hover{border-color:var(--accent2);text-decoration:none}
.rcard b{font-family:Archivo}.rcard .s{color:var(--muted);font-size:11px;font-family:"IBM Plex Mono"}
.gloss{font-size:12.5px;color:var(--muted)}.gloss dt{color:var(--text);font-family:Archivo;font-weight:600;font-size:12px;margin-top:10px}.gloss dd{margin:2px 0 0}
.foot{color:var(--dim);font-size:11px;margin-top:26px;text-align:center}
"""

_HEAD = ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
         '<meta name="viewport" content="width=device-width, initial-scale=1">'
         '<title>pc-tracker</title>'
         '<link rel="preconnect" href="https://fonts.googleapis.com">'
         '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
         '<link href="https://fonts.googleapis.com/css2?family=Archivo:wght@600;700;800&'
         'family=IBM+Plex+Mono:wght@400;500;600&display=swap" rel="stylesheet">'
         f'<style>{_CSS}</style></head><body>')


def report(path="report.html"):
    con = db.connect()
    ts = con.execute("SELECT max(ts) FROM price").fetchone()[0]
    if not ts:
        print("no prices yet; run collect")
        return
    catalog.refresh(con)  # keep listings/price_points current
    prods = _products(con)
    ret = _retailers(con)
    cls = classes.load_classes()
    mcache = {p["id"]: analytics.metrics(con, p["id"]) for p in prods.values()}
    today = date.fromisoformat(ts[:10])

    kpis = "".join(f'<div class="kpi"><div class="n">{v:,}</div><div class="k">{k}</div></div>'
                   if isinstance(v, int) else
                   f'<div class="kpi"><div class="n">{v}</div><div class="k">{k}</div></div>'
                   for v, k in _kpis(con, prods, ts))
    cards = "".join(_build_card(con, ts, n, b, prods, cls, ret, mcache, today)
                    for n, b in load_builds().items())

    doc = (
        _HEAD
        + _ticker(con, prods, mcache)
        + '<div class="wrap"><div class="hbar"><span class="brand">pc<b>tracker</b></span>'
        '<span class="tag">build desk</span>'
        f'<span class="meta">Updated {html.escape(ts[:16])} · prices in ₹ · drop = good (green)</span></div>'
        f'<div class="stat-strip">{kpis}</div>'
        '<div class="howto">📊 <b>How to read this:</b> each build shows its cheapest buildable '
        'cost, where that sits in its all-time range, and a buy-conviction score. Drops are green. '
        '<b>TRACK</b> = no target — judge by the range bar + part alerts. Glossary at the bottom.</div>'
        '<h1 class="section">Your builds — buy now or wait?</h1>'
        '<p class="subnote">Cheapest in-stock parts across all retailers. Click any part to buy.</p>'
        f'<div class="book">{cards}</div>'
        + _value(con, prods)
        + _movement(con, prods, mcache)
        + '<div class="cols"><div><h1 class="section" style="margin-top:0">Recent deal alerts</h1>'
        + _alerts(con)
        + '</div><div><h1 class="section" style="margin-top:0">Retailers</h1>'
        + _retailer_cards(con, ret)
        + '</div></div>'
        + _GLOSSARY
        + f'<p class="foot">pc-tracker · {len(ret)} Indian retailers · history deepens daily · '
        'perf scores curated via part-refresh guide</p></div></body></html>')

    Path(path).write_text(doc, encoding="utf-8")
    con.close()
    print(f"wrote {path}")
