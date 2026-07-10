"""Command-line entrypoint: collect / catalog / snapshot / solve / report / selftest."""
import argparse

import sqlite3
from datetime import datetime, timezone

from . import alerts, catalog, classes, core, db, discover, solver
from .core import DB, ROOT
from .builds import load_builds, snapshot
from .laptops import collect_laptops
from .report import report
from .selftest import selftest
from .serve import serve


def _catalog():
    con = db.connect()
    if not con.execute("SELECT max(ts) FROM price").fetchone()[0]:
        print("no prices yet; run collect")
        return
    stats = catalog.refresh(con)
    con.close()
    print(f"{stats['matched']}/{stats['listings']} listings matched, "
          f"{stats['price_points']} price points")


def _probe(urls):
    for base in urls:
        r = discover.probe(base)
        if r["result"] == "ok":
            print(f"[ok]      {base}  -> {r['type']} (sample {r['sample']})")
            print(f"          add to SOURCES: {r['suggest']}")
        elif r["result"] == "blocked":
            print(f"[blocked] {base}  -> {r['detail']}")
        else:
            print(f"[none]    {base}  -> {r['detail']}")


def _solve():
    con = db.connect()
    if not con.execute("SELECT max(ts) FROM price_points").fetchone()[0]:
        print("no price history; run collect then catalog")
        return
    cls = classes.load_classes()
    for name, build in load_builds().items():
        r = solver.solve(con, build, cls)
        tgt = f" / target ₹{build['target']:,.0f}" if build.get("target") else ""
        print(f"\n{name}: ₹{r['total']:,.0f}{tgt}  {r['status']}")
        for slot, p in r["picks"].items():
            tag = "  ↓ downgraded" if slot in r["downgraded"] else ""
            print(f"  {slot:4} ₹{p['price']:>9,.0f}  {p['name']}  [{p['class']}]{tag}")
        for slot in r["missing"]:
            print(f"  {slot:4} -- no candidate")
    con.close()


def _notify(send):
    con = db.connect()
    if not con.execute("SELECT max(ts) FROM price_points").fetchone()[0]:
        print("no price history; run collect then catalog")
        return
    alerts.notify(con, send=send)
    con.close()


def _backup():
    if not DB.exists():
        print("no prices.db to back up")
        return
    dest = ROOT / "backups"
    dest.mkdir(exist_ok=True)
    out = dest / f"prices-{datetime.now():%Y%m%d}.db"
    # consistent online copy via sqlite's backup API
    src, dst = db.connect(), sqlite3.connect(out)
    with dst:
        src.backup(dst)
    src.close(); dst.close()
    print(f"backed up -> {out}")


def _step(label, fn):
    try:
        fn()
    except Exception as e:  # noqa: BLE001 — pipeline keeps going; report the failure
        print(f"  ! {label} failed: {type(e).__name__}: {e}")


def _run(send):
    """Full daily pipeline: collect -> catalog -> snapshot -> notify -> report -> backup."""
    print(f"== pc-tracker run {datetime.now(timezone.utc).isoformat()} ==")
    _step("collect", lambda: core.collect())
    _step("laptops", collect_laptops)  # before catalog: laptop prices need matching too
    _step("catalog", _catalog)
    _step("snapshot", snapshot)
    _step("notify", lambda: _notify(send))
    _step("report", lambda: report())
    _step("backup", _backup)  # history is the asset; one dated copy/day (backups/ gitignored)
    print("== run complete ==")


def main():
    ap = argparse.ArgumentParser(prog="pctracker")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("collect", help="fetch all sources into the raw price log")
    c.add_argument("--source")
    sub.add_parser("laptops", help="fetch tracked laptop prices (Amazon/Flipkart URLs)")
    pr = sub.add_parser("probe", help="discover a store's JSON endpoint + SOURCES entry")
    pr.add_argument("urls", nargs="+", help="store base URLs, e.g. https://mdcomputers.in")
    sub.add_parser("catalog", help="map listings -> products, rebuild price history")
    sub.add_parser("snapshot", help="evaluate builds and record a snapshot (keyword)")
    sub.add_parser("solve", help="compatibility-aware cheapest build per template")
    n = sub.add_parser("notify", help="evaluate buy/wait alerts (dry-run unless --send)")
    n.add_argument("--send", action="store_true", help="actually send (needs credentials)")
    rn = sub.add_parser("run", help="full pipeline: collect+catalog+snapshot+notify+report")
    rn.add_argument("--send", action="store_true", help="send alerts for real")
    sub.add_parser("report", help="write report.html")
    sv = sub.add_parser("serve", help="always-on HTTP server for report.html")
    sv.add_argument("--host", default=None, help="bind host (default 127.0.0.1; 0.0.0.0 for LAN)")
    sv.add_argument("--port", default=None, type=int, help="bind port (default 8137)")
    sub.add_parser("backup", help="snapshot prices.db into backups/")
    sub.add_parser("selftest", help="offline parse + matching checks")
    a = ap.parse_args()
    {"collect": lambda: core.collect(a.source),
     "laptops": collect_laptops,
     "probe": lambda: _probe(a.urls),
     "catalog": _catalog,
     "snapshot": snapshot,
     "solve": _solve,
     "notify": lambda: _notify(a.send),
     "run": lambda: _run(a.send),
     "report": report,
     "serve": lambda: serve(a.host, a.port),
     "backup": _backup,
     "selftest": selftest}[a.cmd]()


if __name__ == "__main__":
    main()
