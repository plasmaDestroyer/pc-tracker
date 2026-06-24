"""Endpoint discovery: given a store's base URL, find its public JSON product feed.

Run `python3 -m pctracker probe <url> ...` from a network-enabled environment to learn
which adapter a new retailer needs and get a ready-to-paste SOURCES entry."""
from urllib.parse import urlparse

from . import net

# (adapter type, probe path, how to count products in the response)
ENDPOINTS = [
    ("shopify", "/products.json?limit=1", lambda d: len(d.get("products", [])) if isinstance(d, dict) else -1),
    ("woocommerce", "/wp-json/wc/store/v1/products?per_page=1", lambda d: len(d) if isinstance(d, list) else -1),
]


def _slug(base):
    host = urlparse(base).netloc.replace("www.", "")
    return host.split(".")[0]


def probe(base):
    """-> dict describing what (if anything) responds at `base`."""
    base = base.rstrip("/")
    for kind, path, count in ENDPOINTS:
        url = base + path
        try:
            data = net.get_json(url, retries=1)
        except Exception as e:  # noqa: BLE001 — report any failure, keep probing others
            msg = str(e)
            if any(s in msg for s in ("403", "407", "Tunnel connection failed")):
                return {"base": base, "result": "blocked",
                        "detail": f"egress policy denied {urlparse(base).netloc}"}
            continue
        n = count(data)
        if n >= 0:
            return {"base": base, "result": "ok", "type": kind, "sample": n,
                    "suggest": f'"{_slug(base)}": {{"type": "{kind}", '
                               f'"base": "{base}", "trust": 50}},'}
    return {"base": base, "result": "none",
            "detail": "no shopify /products.json or woo store API found"}
