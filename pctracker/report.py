"""Stdlib HTML report (the always-available default; no dependencies).

Sections: build cards with a cost-breakdown bar + total sparkline, a per-product metrics
table with sparklines, and a recent-alerts log. Untrusted retailer data is escaped and
URLs are scheme-checked (XSS). The optional Streamlit/Plotly dashboard lives in dashboard/."""
import html
from pathlib import Path

from . import analytics, catalog, db
from .builds import eval_build, load_builds

COLOR = {"BUY": "#2b8a3e", "WAIT": "#e8a317", "INCOMPLETE": "#888", "TRACK": "#4c9aff"}
_BAR = ["#4c9aff", "#9f7aea", "#2b8a3e", "#e8a317", "#e06c75", "#56b6c2", "#888"]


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


def _breakdown_bar(picks, total):
    if not total:
        return ""
    seg = "".join(
        f'<span title="{html.escape(k)}: {p["price"] / total * 100:.0f}%" '
        f'style="width:{p["price"] / total * 100:.1f}%;background:{_BAR[i % len(_BAR)]}"></span>'
        for i, (k, p) in enumerate(picks.items()))
    return f'<div class=bar>{seg}</div>'


def _build_cards(con, ts):
    cards = []
    for name, b in load_builds().items():
        total, target, status, picks, missing = eval_build(con, ts, b)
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
        tgt = f"target ₹{target:,.0f} · " if target else ""
        cards.append(
            f'<div class=card><h2>{html.escape(name)} '
            f'<span class=badge style="background:{COLOR[status]}">{status}</span></h2>'
            f'<p class=big>₹{total:,.0f} <small>{tgt}cheapest ever ₹{low:,.0f}</small></p>'
            f'{_breakdown_bar(picks, total)}{_spark(hist)}<table>{rows}</table></div>')
    return "".join(cards)


def _analytics_table(con):
    rows = []
    for pid, name in con.execute("SELECT id, name FROM products ORDER BY category, name"):
        m = analytics.metrics(con, pid)
        if not m:
            continue
        series = [p for _, p in analytics.daily_series(con, pid)]
        ma30 = f"₹{m['ma30']:,.0f}" if m["ma30"] else "—"
        rows.append(
            f"<tr><td>{html.escape(name)}</td><td>₹{m['current']:,.0f}</td>"
            f"<td>{ma30}</td><td>₹{m['all_time_low']:,.0f}</td>"
            f"<td>{m['z_score']:+.2f}</td><td>{m['trend_pct']:+.1f}%</td>"
            f"<td>{_spark(series, w=120, h=24)}</td></tr>")
    if not rows:
        return ""
    return ('<div class=card><h2>Product price metrics</h2><table>'
            '<tr><th>product</th><th>current</th><th>30d avg</th><th>all-time low</th>'
            f'<th>z</th><th>7d trend</th><th>history</th></tr>{"".join(rows)}</table></div>')


def _alerts_log(con):
    rows = con.execute(
        "SELECT item_type, item_id, alert_type, price, last_sent FROM alerts "
        "ORDER BY last_sent DESC LIMIT 20").fetchall()
    if not rows:
        return ""
    body = "".join(
        f"<tr><td>{html.escape(it[:6])}</td><td>{html.escape(name)}</td>"
        f'<td style="color:{COLOR.get(at, "#888")}">{html.escape(at)}</td>'
        f"<td>₹{price:,.0f}</td><td>{html.escape(sent[:10])}</td></tr>"
        for it, name, at, price, sent in rows)
    return ('<div class=card><h2>Recent alerts</h2><table>'
            '<tr><th>kind</th><th>item</th><th>signal</th><th>price</th><th>sent</th></tr>'
            f'{body}</table></div>')


def _value_section(con):
    rows = analytics.value_table(con)
    if not rows:
        return ""
    best = {}  # rows sorted by (category, per_unit) -> first per category is best value
    for r in rows:
        best.setdefault(r["category"], r["per_unit"])
    body = "".join(
        f"<tr><td>{html.escape(r['category'])}</td>"
        f"<td>{'★ ' if r['per_unit'] == best[r['category']] else ''}{html.escape(r['name'])}</td>"
        f"<td>₹{r['price']:,.0f}</td><td>{r['basis']}</td><td>{r['per_unit']:,.2f}</td></tr>"
        for r in rows)
    return ('<div class=card><h2>Value ranking <small>(lower = better; ★ best in class)</small></h2>'
            '<table><tr><th>category</th><th>product</th><th>price</th>'
            f'<th>basis</th><th>per-unit</th></tr>{body}</table></div>')


def report(path="report.html"):
    con = db.connect()
    ts = con.execute("SELECT max(ts) FROM price").fetchone()[0]
    if not ts:
        print("no prices yet; run collect")
        return
    catalog.refresh(con)  # keep listings/price_points current for the metrics table
    doc = (
        '<!doctype html><meta charset=utf-8><title>pc-tracker</title><style>'
        'body{font:15px system-ui;max-width:820px;margin:2rem auto;background:#111;color:#eee}'
        '.card{background:#1c1c1c;padding:1rem 1.4rem;border-radius:10px;margin:1rem 0}'
        '.badge{font-size:.7em;padding:.15em .6em;border-radius:6px;color:#fff;vertical-align:middle}'
        '.big{font-size:1.8em;margin:.2em 0}small{color:#999;font-size:.5em}'
        '.bar{display:flex;height:14px;border-radius:7px;overflow:hidden;margin:.4rem 0}'
        '.bar span{display:block}'
        'table{width:100%;border-collapse:collapse;margin-top:.6rem;font-size:.9em}'
        'th{text-align:left;color:#999;font-weight:600}'
        'td,th{padding:.3em .4em;border-top:1px solid #333}a{color:#7ab7ff;text-decoration:none}'
        f'</style><h1>pc-tracker</h1><p>latest prices: {ts[:16]}</p>'
        f'{_build_cards(con, ts)}{_value_section(con)}{_analytics_table(con)}{_alerts_log(con)}')
    Path(path).write_text(doc, encoding="utf-8")
    con.close()
    print(f"wrote {path}")
