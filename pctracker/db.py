"""SQLite schema + a tiny forward-only migration. One file, zero ops."""
import sqlite3

from .core import DB

SCHEMA_VERSION = 2

# Raw ingest log (Phase 1) + normalized catalog (Phase 2). The `price` table stays
# the source of truth for scrapes; listings/price_points are derived from it by catalog.py.
_DDL = """
CREATE TABLE IF NOT EXISTS price(
    ts TEXT, retailer TEXT, sku TEXT, name TEXT,
    price REAL, in_stock INTEGER, url TEXT);

CREATE TABLE IF NOT EXISTS build_snapshot(
    ts TEXT, build TEXT, total REAL, target REAL, status TEXT, detail TEXT);

CREATE TABLE IF NOT EXISTS retailers(
    id INTEGER PRIMARY KEY, name TEXT UNIQUE, base_url TEXT, trust_score INTEGER DEFAULT 50);

CREATE TABLE IF NOT EXISTS products(
    id INTEGER PRIMARY KEY, name TEXT UNIQUE, category TEXT, brand TEXT,
    specs_json TEXT, class_id TEXT);

CREATE TABLE IF NOT EXISTS listings(
    id INTEGER PRIMARY KEY, retailer_id INTEGER, sku TEXT, product_id INTEGER,
    raw_name TEXT, url TEXT, confidence REAL,
    UNIQUE(retailer_id, sku));

CREATE TABLE IF NOT EXISTS price_points(
    id INTEGER PRIMARY KEY, product_id INTEGER, retailer_id INTEGER,
    price REAL, in_stock INTEGER, ts TEXT);

-- Manual corrections: force a (retailer, sku) onto a product (overrides fuzzy match).
CREATE TABLE IF NOT EXISTS product_override(
    retailer TEXT, sku TEXT, product_name TEXT,
    UNIQUE(retailer, sku));

-- Sent-alert ledger for de-duplication (one row per item+alert_type).
CREATE TABLE IF NOT EXISTS alerts(
    item_type TEXT, item_id TEXT, alert_type TEXT, price REAL, last_sent TEXT,
    UNIQUE(item_type, item_id, alert_type));

CREATE INDEX IF NOT EXISTS ix_price_ts ON price(ts);
CREATE INDEX IF NOT EXISTS ix_pp_product_ts ON price_points(product_id, ts);
CREATE INDEX IF NOT EXISTS ix_snap_build ON build_snapshot(build, ts);
"""


def connect():
    con = sqlite3.connect(DB)
    con.executescript(_DDL)
    con.execute("CREATE TABLE IF NOT EXISTS schema_version(v INTEGER)")
    row = con.execute("SELECT v FROM schema_version").fetchone()
    if row is None:
        con.execute("INSERT INTO schema_version VALUES(?)", (SCHEMA_VERSION,))
    # Future migrations: compare row[0] to SCHEMA_VERSION and ALTER as needed.
    con.commit()
    return con
