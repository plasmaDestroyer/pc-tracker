"""Command-line entrypoint: collect / catalog / snapshot / report / selftest."""
import argparse

from . import catalog, core, db
from .builds import snapshot
from .report import report
from .selftest import selftest


def _catalog():
    con = db.connect()
    if not con.execute("SELECT max(ts) FROM price").fetchone()[0]:
        print("no prices yet; run collect")
        return
    stats = catalog.refresh(con)
    con.close()
    print(f"{stats['matched']}/{stats['listings']} listings matched, "
          f"{stats['price_points']} price points")


def main():
    ap = argparse.ArgumentParser(prog="pctracker")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("collect", help="fetch all sources into the raw price log")
    c.add_argument("--source")
    sub.add_parser("catalog", help="map listings -> products, rebuild price history")
    sub.add_parser("snapshot", help="evaluate builds and record a snapshot")
    sub.add_parser("report", help="write report.html")
    sub.add_parser("selftest", help="offline parse + matching checks")
    a = ap.parse_args()
    {"collect": lambda: core.collect(a.source),
     "catalog": _catalog,
     "snapshot": snapshot,
     "report": report,
     "selftest": selftest}[a.cmd]()


if __name__ == "__main__":
    main()
