"""Cost-minimizing, compatibility-aware build solver.

Given a build template (slots -> primary class + cheaper `alts`), pick the cheapest
in-stock product per slot such that all compatibility rules hold, minimizing total price.
Uses branch-and-bound: candidates per slot are price-sorted, branches are pruned once the
partial total plus the cheapest possible remainder can't beat the best build found, and
any partial assignment that violates a compat rule is dropped."""
import json

from . import compat


def _products_meta(con):
    """-> {name: {id, specs}} for the whole catalog."""
    out = {}
    for pid, name, specs in con.execute("SELECT id, name, specs_json FROM products"):
        out[name] = {"id": pid, "specs": json.loads(specs or "{}")}
    return out


def _cheapest(con, product_id):
    """Cheapest in-stock listing for a product on its latest day. -> (price, retailer) or None."""
    return con.execute(
        "SELECT pp.price, r.name FROM price_points pp JOIN retailers r ON r.id=pp.retailer_id "
        "WHERE pp.product_id=? AND pp.in_stock=1 AND pp.price>0 "
        "AND substr(pp.ts,1,10)=(SELECT max(substr(ts,1,10)) FROM price_points "
        "                        WHERE product_id=pp.product_id) "
        "ORDER BY pp.price ASC, r.trust_score DESC LIMIT 1",
        (product_id,),
    ).fetchone()


def _candidates(con, meta, classes, part):
    """Price-sorted candidate products for one slot, across its primary + alt classes."""
    class_ids = [part["class"], *part.get("alts", [])] if part.get("class") else []
    cands = []
    for rank, cid in enumerate(class_ids):
        for pname in classes.get(cid, {}).get("products", []):
            m = meta.get(pname)
            if not m:
                continue
            row = _cheapest(con, m["id"])
            if not row:
                continue
            cands.append({"name": pname, "price": row[0], "retailer": row[1],
                          "class": cid, "rank": rank, "specs": m["specs"]})
    cands.sort(key=lambda c: c["price"])
    return cands


def solve(con, build, classes):
    """Solve one build. -> {total, status, picks, missing, downgraded}."""
    meta = _products_meta(con)
    slots, missing = [], []
    for slot, part in build["parts"].items():
        cands = _candidates(con, meta, classes, part)
        (slots if cands else missing).append((slot, cands) if cands else slot)

    # cheapest-remaining lower bound for branch-and-bound pruning
    floor = [0.0] * (len(slots) + 1)
    for i in range(len(slots) - 1, -1, -1):
        floor[i] = floor[i + 1] + slots[i][1][0]["price"]

    best = {"total": float("inf"), "picks": {}}

    def dfs(i, specs, info, total):
        if total + floor[i] >= best["total"]:
            return
        if i == len(slots):
            best["total"], best["picks"] = total, dict(info)
            return
        slot, cands = slots[i]
        for c in cands:
            if total + c["price"] + floor[i + 1] >= best["total"]:
                break  # cands sorted asc -> no cheaper option remains
            specs[slot] = c["specs"]
            if not compat.violations(specs):
                info[slot] = c
                dfs(i + 1, specs, info, total + c["price"])
                del info[slot]
            del specs[slot]

    dfs(0, {}, {}, 0.0)

    if best["total"] == float("inf"):
        # no compatible full assignment over the present slots
        return {"total": 0.0, "status": "INFEASIBLE", "picks": {},
                "missing": missing, "downgraded": []}
    picks = {s: {"name": c["name"], "price": c["price"], "retailer": c["retailer"],
                 "class": c["class"]} for s, c in best["picks"].items()}
    downgraded = [s for s, c in best["picks"].items() if c["rank"] > 0]
    target = build.get("target")
    status = ("INCOMPLETE" if missing else
              "BUY" if target and best["total"] <= target else "WAIT")
    return {"total": best["total"], "status": status, "picks": picks,
            "missing": missing, "downgraded": downgraded}
