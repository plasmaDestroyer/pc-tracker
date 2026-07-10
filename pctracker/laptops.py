"""Laptop fit-scoring + targeted price collection.

Laptops are whole units (no compat solver). Two jobs:
  1. fit_score() — rank laptops against the buyer's ranked criteria (LAPTOP-PROFILE.md).
  2. collect_laptops() — fetch each shortlisted laptop's exact product URLs into the raw
     `price` log, so catalog.refresh() -> price_points -> analytics/report all work unchanged.
"""
import tomllib
from datetime import datetime, timezone

from .core import ROOT

# Buyer's 12 ranked criteria, highest priority first (see LAPTOP-PROFILE.md ranking).
# Linear weights: linux=12 (top) ... value=1 (bottom) — matches "price ranked last".
CRITERIA = ["linux", "battery", "build", "keyboard", "trackpad", "perf",
            "thermals", "portability", "display", "repair", "gaming", "value"]
WEIGHTS = {c: len(CRITERIA) - i for i, c in enumerate(CRITERIA)}


def load_laptops():
    """-> list of [[laptop]] dicts from laptops.toml (empty if the file is absent)."""
    lp = ROOT / "laptops.toml"
    if not lp.exists():
        return []
    with open(lp, "rb") as f:
        return tomllib.load(f).get("laptop", [])


def fit_score(scores):
    """Weighted 0-100 fit from 0-5 per-criterion sub-scores. Missing criteria count as 0.

    fit = 100 * Σ(weightᵢ · clamp(scoreᵢ,0,5)) / (5 · Σ weightᵢ)."""
    wsum = sum(WEIGHTS.values())
    got = sum(WEIGHTS[c] * min(5, max(0, scores.get(c, 0))) for c in CRITERIA)
    return round(100 * got / (5 * wsum))


def ranked(laptops=None):
    """-> laptops sorted best-fit-first, each annotated with a computed `fit`."""
    laptops = load_laptops() if laptops is None else laptops
    out = [dict(l, fit=fit_score(l.get("scores", {}))) for l in laptops]
    out.sort(key=lambda l: -l["fit"])
    return out


def collect_laptops(con=None):
    """Fetch every tracked laptop's product URLs into the raw `price` log. Best-effort:
    a blocked/missing page is skipped, never fatal. No-op if laptops.toml has no URLs."""
    from . import db
    from .adapters import browser

    own = con is None
    con = db.connect() if own else con
    ts = datetime.now(timezone.utc).isoformat()
    n = 0
    for l in load_laptops():
        for retailer, url in (l.get("urls") or {}).items():
            if not url:
                continue
            try:
                pp = browser.fetch_price(retailer, url, l["name"])
            except Exception as e:  # noqa: BLE001 — one bad page must not sink the run
                print(f"  ! {l['name']} @ {retailer}: {type(e).__name__}: {e}")
                continue
            if pp is None:
                print(f"  - {l['name']} @ {retailer}: no price (blocked or OOS)")
                continue
            con.execute("INSERT INTO price VALUES(?,?,?,?,?,?,?)",
                        (ts, pp.retailer, pp.sku, pp.name, pp.price, int(pp.in_stock), pp.url))
            n += 1
    con.commit()
    if own:
        con.close()
    print(f"{n} laptop price(s) @ {ts}")
    return n
