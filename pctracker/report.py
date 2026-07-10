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

from . import alerts, analytics, catalog, classes, db
from .builds import eval_build, load_builds
from .core import ROOT
from .laptops import fit_score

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
        if p["cat"] == "laptop":  # laptops have their own section
            continue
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


# ---------- laptops (fit-scored shortlist) ----------

def _lx_badge(score):
    lbl, cls = (("excellent", "lx-hi") if score >= 5 else
                ("good", "lx-hi") if score >= 4 else
                ("fair", "lx-mid") if score >= 3 else
                ("risky", "lx-lo"))
    return f'<span class="chip {cls}">Linux: {lbl}</span>'


def _laptops(con, prods, mcache):
    """Best-fit-first laptop shortlist: weighted fit + Linux badge + price/buy-wait."""
    laps = [(name, p) for name, p in prods.items() if p["cat"] == "laptop"]
    if not laps:
        return ""
    laps.sort(key=lambda kv: -fit_score(kv[1]["specs"].get("scores", {})))
    top = fit_score(laps[0][1]["specs"].get("scores", {}))
    rows = []
    for name, p in laps:
        sp = p["specs"]
        sc = sp.get("scores", {})
        fit = fit_score(sc)
        m = mcache.get(p["id"])
        if m:
            price = f'₹{m["current"]:,.0f}'
            atl = f'₹{m["all_time_low"]:,.0f}'
            kind, _why = alerts.classify(m)
            vcls, vtxt = ({"BUY": ("buy", "BUY"), "WAIT": ("wait", "WAIT")}
                          .get(kind, ("hold", "HOLD")))
            spark = _spark([v for _, v in analytics.daily_series(con, p["id"])],
                           stroke="#34D399" if m["trend_pct"] <= 0 else "#FB7185")
        else:
            price, atl, spark, vcls, vtxt = "—", "—", "", "hold", "no price yet"
        specs_txt = " · ".join(x for x in [
            sp.get("cpu"),
            f'{sp["ram_gb"]}GB' if sp.get("ram_gb") else "",
            f'{sp["ssd_gb"]}GB SSD' if sp.get("ssd_gb") else "",
            f'{sp["weight_kg"]}kg' if sp.get("weight_kg") else "",
            f'{sp["battery_wh"]}Wh' if sp.get("battery_wh") else "",
            sp.get("panel", "")] if x)
        star = ' <span class="best">★ best fit</span>' if fit == top else ""
        fitbar = f'<span class="fit"><i style="width:{fit}%"></i></span>'
        rows.append(
            f'<tr><td class="nm">{html.escape(name)}<small>{html.escape(specs_txt)}</small></td>'
            f'<td>{fit}{fitbar}</td><td>{_lx_badge(sc.get("linux", 0))}{star}</td>'
            f'<td>{price}</td><td>{atl}</td><td>{spark}</td>'
            f'<td><span class="call {vcls}">{vtxt}</span></td></tr>')
    return ('<h1 class="section">Laptops — best fit for you</h1>'
            '<p class="subnote">Ranked by weighted fit against your criteria '
            '(Linux #1 … price #12). Sub-scores are researched seeds; refresh via the '
            'laptop-refresh guide. Price/verdict show once a marketplace URL is tracked.</p>'
            '<div class="card"><table class="tbl"><tr><th>laptop</th><th>fit /100</th>'
            '<th>Linux</th><th>price</th><th>all-time low</th><th>history</th><th>verdict</th></tr>'
            f'{"".join(rows)}</table></div>')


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
        (sum(p["cat"] != "laptop" for p in prods.values()), "parts watched"),
        (sum(p["cat"] == "laptop" for p in prods.values()), "laptops tracked"),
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

_ASSETS = Path(__file__).resolve().parent / "assets"
# CSS + theme JS live as editable sibling files; inlined at build time so report.html
# stays a single self-contained file. .strip() -> file trailing newlines don't shift output.
_CSS = (_ASSETS / "report.css").read_text(encoding="utf-8").strip()
_THEME_JS = (_ASSETS / "report.js").read_text(encoding="utf-8").strip()

# favicon = logo A (bracket chip: [ ] enclosing a silicon-die grid), inline SVG data URI
_FAVICON = ("data:image/svg+xml,"
            "%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E"
            "%3Cg fill='%2322D3EE'%3E"
            "%3Cpath d='M3 4h5v3H6v18h2v3H3z'/%3E%3Cpath d='M29 4h-5v3h2v18h-2v3h5z'/%3E"
            "%3Crect x='11' y='11' width='3.4' height='3.4'/%3E%3Crect x='17' y='11' width='3.4' height='3.4'/%3E"
            "%3Crect x='11' y='17' width='3.4' height='3.4'/%3E%3Crect x='17' y='17' width='3.4' height='3.4'/%3E"
            "%3C/g%3E%3C/svg%3E")

_HEAD = ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
         '<meta name="viewport" content="width=device-width, initial-scale=1">'
         '<title>pc-tracker</title>'
         f'<link rel="icon" href="{_FAVICON}">'
         '<link rel="preconnect" href="https://fonts.googleapis.com">'
         '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
         '<link href="https://fonts.googleapis.com/css2?family=Archivo:wght@600;700;800&'
         'family=IBM+Plex+Mono:wght@400;500;600&display=swap" rel="stylesheet">'
         f'<style>\n{_CSS}\n</style>'
         f'<script>{_THEME_JS}</script></head><body>')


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

    lap = _laptops(con, prods, mcache)
    tabs = ('<div class="tabs">'
            '<button class="tabbtn on" data-tab="desk" onclick="showTab(\'desk\')">desk</button>'
            '<button class="tabbtn" data-tab="laptops" onclick="showTab(\'laptops\')">laptops</button>'
            '</div>') if lap else ""

    doc = (
        _HEAD
        + _ticker(con, prods, mcache)
        + '<div class="wrap"><div class="hbar"><span class="brand">pc_tracker<span class="cur"></span></span>'
        '<span class="tag">build desk</span>'
        + tabs
        + '<button id="themebtn" class="themebtn" onclick="cycleTheme()">theme</button>'
        f'<span class="meta">Updated {html.escape(ts[:16])} · prices in ₹ · drop = good (green)</span></div>'
        f'<div class="stat-strip">{kpis}</div>'
        '<div id="tab-desk" class="tabpane on">'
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
        + '</div>'
        + (f'<div id="tab-laptops" class="tabpane">{lap}</div>' if lap else "")
        + f'<p class="foot">pc-tracker · {len(ret)} Indian retailers · history deepens daily · '
        'perf scores curated via part-refresh guide</p></div>'
        "<script>document.getElementById('themebtn').textContent='theme: '"
        "+(document.documentElement.dataset.theme||'obsidian');"
        "(t=>showTab(document.getElementById('tab-'+t)?t:'desk'))"
        "((()=>{try{return localStorage.getItem('pct-tab')}catch(e){return null}})()||'desk')"
        "</script></body></html>")

    Path(path).write_text(doc, encoding="utf-8")
    con.close()
    print(f"wrote {path}")
