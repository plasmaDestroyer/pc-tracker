"""Map raw scraped listings -> canonical products, and derive per-product price history.

Matching is keyword-precise (the seed's all/not rules) with a difflib confidence score,
plus a manual product_override escape hatch. Rebuilding listings + price_points from the
raw `price` log is idempotent, so it's safe to run after every collect."""
import json
import tomllib
from difflib import SequenceMatcher

from .core import LAPTOP_RETAILERS, ROOT, SOURCES


def load_seed():
    """-> list of rules: {name, category, brand, all[], not[], specs{}}.

    Merges catalog.toml parts + laptops.toml laptops (category="laptop") so both flow
    through the same match -> price_points pipeline. Laptop `scores` ride inside specs."""
    with open(ROOT / "catalog.toml", "rb") as f:
        rules = tomllib.load(f)["product"]
    lp = ROOT / "laptops.toml"
    if lp.exists():
        with open(lp, "rb") as f:
            for l in tomllib.load(f).get("laptop", []):
                specs = dict(l.get("specs", {}))
                specs["scores"] = l.get("scores", {})
                rules.append({"name": l["name"], "category": "laptop",
                              "brand": l.get("brand", ""), "all": l.get("all", []),
                              "not": l.get("not", []), "specs": specs})
    return rules


def best_match(raw_name, rules):
    """Most-specific seed product matching `raw_name`. -> (rule, confidence) or (None, 0)."""
    lname = raw_name.lower()
    best, best_score = None, -1
    for r in rules:
        if all(k.lower() in lname for k in r.get("all", [])) and not any(
            k.lower() in lname for k in r.get("not", [])
        ):
            score = len(r.get("all", []))
            if score > best_score:
                best, best_score = r, score
    if not best:
        return None, 0.0
    conf = SequenceMatcher(None, lname, best["name"].lower()).ratio()
    return best, round(conf, 3)


def _upsert_retailers(con):
    for name, cfg in {**SOURCES, **LAPTOP_RETAILERS}.items():
        con.execute(
            "INSERT INTO retailers(name, base_url, trust_score) VALUES(?,?,?) "
            "ON CONFLICT(name) DO UPDATE SET base_url=excluded.base_url, "
            "trust_score=excluded.trust_score",
            (name, cfg["base"], cfg.get("trust", 50)),
        )
    return {n: i for i, n in con.execute("SELECT id, name FROM retailers")}


def _upsert_products(con, rules):
    for r in rules:
        con.execute(
            "INSERT INTO products(name, category, brand, specs_json) VALUES(?,?,?,?) "
            "ON CONFLICT(name) DO UPDATE SET category=excluded.category, "
            "brand=excluded.brand, specs_json=excluded.specs_json",
            (r["name"], r["category"], r.get("brand", ""), json.dumps(r.get("specs", {}))),
        )
    return {n: i for i, n in con.execute("SELECT id, name FROM products")}


def refresh(con):
    """Rebuild listings + price_points from the raw `price` log. Returns counts."""
    rules = load_seed()
    rid = _upsert_retailers(con)
    pid = _upsert_products(con, rules)
    overrides = {(r, s): name for r, s, name in con.execute(
        "SELECT retailer, sku, product_name FROM product_override")}

    con.execute("DELETE FROM listings")
    con.execute("DELETE FROM price_points")

    # Distinct (retailer, sku) -> resolved product, using newest name/url seen.
    distinct = con.execute(
        "SELECT retailer, sku, name, url FROM price "
        "GROUP BY retailer, sku HAVING ts = max(ts)").fetchall()
    listing_product = {}
    for retailer, sku, name, url in distinct:
        forced = overrides.get((retailer, sku))
        if forced and forced in pid:
            prod_name, conf = forced, 1.0
        else:
            rule, conf = best_match(name, rules)
            prod_name = rule["name"] if rule else None
        product_id = pid.get(prod_name) if prod_name else None
        listing_product[(retailer, sku)] = product_id
        con.execute(
            "INSERT INTO listings(retailer_id, sku, product_id, raw_name, url, confidence) "
            "VALUES(?,?,?,?,?,?)",
            (rid.get(retailer), sku, product_id, name, url, conf),
        )

    n_pp = 0
    for ts, retailer, sku, price, in_stock in con.execute(
            "SELECT ts, retailer, sku, price, in_stock FROM price"):
        product_id = listing_product.get((retailer, sku))
        if product_id is None or not price or price <= 0:
            continue
        con.execute(
            "INSERT INTO price_points(product_id, retailer_id, price, in_stock, ts) "
            "VALUES(?,?,?,?,?)",
            (product_id, rid.get(retailer), price, in_stock, ts),
        )
        n_pp += 1
    con.commit()
    matched = sum(1 for v in listing_product.values() if v is not None)
    return {"listings": len(distinct), "matched": matched, "price_points": n_pp}
