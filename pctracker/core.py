"""Shared bits: paths, HTTP, the scraped-record dataclass, source registry, collect()."""
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from . import net

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "prices.db"
UA = net.UA

# ponytail: sources hardcoded; trust_score (0-100) breaks price ties in the solver.
SOURCES = {
    "elitehubs": {"type": "shopify", "base": "https://elitehubs.com", "trust": 70},
    "primeabgb": {"type": "woocommerce", "base": "https://www.primeabgb.com", "trust": 85},
    "pcstudio": {"type": "woocommerce", "base": "https://www.pcstudio.in", "trust": 75},
    # added via `probe` (Phase 4); not on the named-trusted list -> conservative trust.
    "vishalperipherals": {"type": "shopify", "base": "https://www.vishalperipherals.com", "trust": 50},
    "ezpzsolutions": {"type": "woocommerce", "base": "https://ezpzsolutions.in", "trust": 50},
}

# Marketplaces we price-track laptops on (whole units, targeted product-URL fetch — NOT
# crawled by collect(); see pctracker/laptops.py). Registered as retailers so laptop
# price_points resolve a retailer_id/trust.
LAPTOP_RETAILERS = {
    "amazon": {"base": "https://www.amazon.in", "trust": 80},
    "flipkart": {"base": "https://www.flipkart.com", "trust": 70},
}


@dataclass
class ProductPrice:
    retailer: str
    sku: str
    name: str
    price: float
    in_stock: bool
    url: str


def _get(url):
    """GET a URL and parse JSON (rate-limited + retried). Patched out in selftest."""
    return net.get_json(url)


def collect(only=None):
    """Fetch every source (or just `only`) into the raw `price` ingest log."""
    from . import db
    from .adapters import COLLECTORS

    ts = datetime.now(timezone.utc).isoformat()
    con, total = db.connect(), 0
    for name, cfg in SOURCES.items():
        if only and name != only:
            continue
        n = 0
        try:
            for pp in COLLECTORS[cfg["type"]](name, cfg["base"]):
                con.execute(
                    "INSERT INTO price VALUES(?,?,?,?,?,?,?)",
                    (ts, pp.retailer, pp.sku, pp.name, pp.price, int(pp.in_stock), pp.url),
                )
                n += 1
        except Exception as e:  # one bad source must not sink the whole run
            print(f"  ! {name}: {type(e).__name__}: {e}")
        if n == 0:
            print(f"  WARN: {name} returned 0 products (blocked host or layout change?)")
        total += n
    con.commit()
    con.close()
    print(f"{total} prices @ {ts}")
