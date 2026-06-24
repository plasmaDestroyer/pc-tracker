"""Shared bits: paths, HTTP, the scraped-record dataclass, source registry, collect()."""
import json
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "prices.db"
UA = "Mozilla/5.0 (pc-tracker)"

# ponytail: sources hardcoded; trust_score (0-100) breaks price ties in the solver.
SOURCES = {
    "elitehubs": {"type": "shopify", "base": "https://elitehubs.com", "trust": 70},
    "primeabgb": {"type": "woocommerce", "base": "https://www.primeabgb.com", "trust": 85},
    "pcstudio": {"type": "woocommerce", "base": "https://www.pcstudio.in", "trust": 75},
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
    """GET a URL and parse JSON. Patched out in selftest (no network)."""
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def collect(only=None):
    """Fetch every source (or just `only`) into the raw `price` ingest log."""
    from . import db
    from .adapters import COLLECTORS

    ts = datetime.now(timezone.utc).isoformat()
    con, n = db.connect(), 0
    for name, cfg in SOURCES.items():
        if only and name != only:
            continue
        for pp in COLLECTORS[cfg["type"]](name, cfg["base"]):
            con.execute(
                "INSERT INTO price VALUES(?,?,?,?,?,?,?)",
                (ts, pp.retailer, pp.sku, pp.name, pp.price, int(pp.in_stock), pp.url),
            )
            n += 1
    con.commit()
    con.close()
    print(f"{n} prices @ {ts}")
