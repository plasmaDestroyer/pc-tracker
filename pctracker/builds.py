"""Build evaluation (Phase 1 keyword matching, kept during the transition to the solver).

Reads the raw `price` log directly. Phase 3's solver.py replaces match_part with
class- and compatibility-aware selection; this stays as the fallback path."""
import json
import tomllib
from datetime import datetime, timezone

from . import db
from .core import ROOT


def load_builds():
    with open(ROOT / "builds.toml", "rb") as f:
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


def match_any(con, ts, spec):
    """Cheapest listing matching `spec`. Supports `any` = list of {all,not} sub-specs
    (OR across acceptable models, e.g. several good PSUs) so one model going out of
    stock doesn't break the slot. -> row or None."""
    if spec.get("any"):
        cands = [c for c in (match_part(con, ts, s) for s in spec["any"]) if c]
        return min(cands, key=lambda r: r[1]) if cands else None
    return match_part(con, ts, spec)


def eval_build(con, ts, b):
    """-> (total, target, status, picks, missing) for build `b` at price `ts`."""
    picks, total, missing = {}, 0.0, []
    for part, spec in b["parts"].items():
        row = match_any(con, ts, spec)
        if not row:
            missing.append(part)
            continue
        picks[part] = {"name": row[0], "price": row[1], "retailer": row[2],
                       "sku": row[3], "url": row[4]}
        total += row[1]
    target = b.get("target")
    # no target -> TRACK (neutral): buy signals come from per-part alerts, not a build cap
    status = ("INCOMPLETE" if missing else
              "TRACK" if not target else "BUY" if total <= target else "WAIT")
    return total, target, status, picks, missing


def snapshot():
    con = db.connect()
    ts = con.execute("SELECT max(ts) FROM price").fetchone()[0]
    if not ts:
        print("no prices yet; run collect")
        return
    snap = datetime.now(timezone.utc).isoformat()
    for name, b in load_builds().items():
        total, target, status, picks, missing = eval_build(con, ts, b)
        con.execute("INSERT INTO build_snapshot VALUES(?,?,?,?,?,?)",
                    (snap, name, total, target, status,
                     json.dumps({"picks": picks, "missing": missing})))
        tgt = f" / target ₹{target:,.0f}" if target else ""
        print(f"\n{name}: ₹{total:,.0f}{tgt}  {status}")
        for part, p in picks.items():
            print(f"  {part:4} ₹{p['price']:>9,.0f}  {p['name'][:60]}")
        for part in missing:
            print(f"  {part:4} -- no match")
    con.commit()
    con.close()
