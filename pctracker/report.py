"""Stdlib HTML report: build cards (Phase 1) + a per-product analytics table (Phase 2).

No dependencies. Untrusted retailer data is escaped; URLs are scheme-checked (XSS)."""
import html
from pathlib import Path

from . import analytics, catalog, db
from .builds import eval_build, load_builds

COLOR = {"BUY": "#2b8a3e", "WAIT": "#e8a317", "INCOMPLETE": "#888"}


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
        tgt = f"₹{target:,.0f}" if target else "—"
        cards.append(
            f'<div class=card><h2>{html.escape(name)} '
            f'<span class=badge style="background:{COLOR[status]}">'
            f'{status}</span></h2><p class=big>₹{total:,.0f} <small>/ target {tgt} · '
            f'cheapest ever ₹{low:,.0f}</small></p>{_spark(hist)}<table>{rows}</table></div>')
    return "".join(cards)


def _analytics_table(con):
    data = analytics.all_metrics(con)
    if not data:
        return ""
    rows = []
    for name, m in data.items():
        ma30 = f"₹{m['ma30']:,.0f}" if m["ma30"] else "—"
        rows.append(
            f"<tr><td>{html.escape(name)}</td><td>₹{m['current']:,.0f}</td>"
            f"<td>{ma30}</td><td>₹{m['all_time_low']:,.0f}</td>"
            f"<td>{m['z_score']:+.2f}</td><td>{m['trend_pct']:+.1f}%</td></tr>")
    return ('<div class=card><h2>Product price metrics</h2><table>'
            '<tr><th>product</th><th>current</th><th>30d avg</th><th>all-time low</th>'
            f'<th>z</th><th>7d trend</th></tr>{"".join(rows)}</table></div>')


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
        'table{width:100%;border-collapse:collapse;margin-top:.6rem;font-size:.9em}'
        'th{text-align:left;color:#999;font-weight:600}'
        'td,th{padding:.3em .4em;border-top:1px solid #333}a{color:#7ab7ff;text-decoration:none}'
        f'</style><h1>pc-tracker</h1><p>latest prices: {ts[:16]}</p>'
        f'{_build_cards(con, ts)}{_analytics_table(con)}')
    Path(path).write_text(doc, encoding="utf-8")
    con.close()
    print(f"wrote {path}")
