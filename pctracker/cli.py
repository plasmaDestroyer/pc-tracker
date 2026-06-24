"""Command-line entrypoint: collect / catalog / snapshot / solve / report / selftest."""
import argparse

from . import catalog, classes, core, db, discover, solver
from .builds import load_builds, snapshot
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
        tgt = f"{build['target']:,.0f}" if build.get("target") else "-"
        print(f"\n{name}: ₹{r['total']:,.0f} / target ₹{tgt}  {r['status']}")
        for slot, p in r["picks"].items():
            tag = "  ↓ downgraded" if slot in r["downgraded"] else ""
            print(f"  {slot:4} ₹{p['price']:>9,.0f}  {p['name']}  [{p['class']}]{tag}")
        for slot in r["missing"]:
            print(f"  {slot:4} -- no candidate")
    con.close()


def main():
    ap = argparse.ArgumentParser(prog="pctracker")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("collect", help="fetch all sources into the raw price log")
    c.add_argument("--source")
    pr = sub.add_parser("probe", help="discover a store's JSON endpoint + SOURCES entry")
    pr.add_argument("urls", nargs="+", help="store base URLs, e.g. https://mdcomputers.in")
    sub.add_parser("catalog", help="map listings -> products, rebuild price history")
    sub.add_parser("snapshot", help="evaluate builds and record a snapshot (keyword)")
    sub.add_parser("solve", help="compatibility-aware cheapest build per template")
    sub.add_parser("report", help="write report.html")
    sub.add_parser("selftest", help="offline parse + matching checks")
    a = ap.parse_args()
    {"collect": lambda: core.collect(a.source),
     "probe": lambda: _probe(a.urls),
     "catalog": _catalog,
     "snapshot": snapshot,
     "solve": _solve,
     "report": report,
     "selftest": selftest}[a.cmd]()


if __name__ == "__main__":
    main()
