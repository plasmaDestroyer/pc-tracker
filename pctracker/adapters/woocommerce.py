"""WooCommerce: the Store API (/wp-json/wc/store/v1) returns JSON without auth."""
from .. import core
from ..core import ProductPrice


def woocommerce(retailer, base):
    """Yield ProductPrice from a WooCommerce Store API (/wp-json/wc/store/v1)."""
    page = 1
    while True:
        data = core._get(f"{base}/wp-json/wc/store/v1/products?per_page=100&page={page}")
        if not data:
            return
        for p in data:
            pr = p.get("prices") or {}
            raw = str(pr.get("price") or "0")
            price = int(raw) / (10 ** pr.get("currency_minor_unit", 2)) if raw.isdigit() else 0.0
            yield ProductPrice(
                retailer=retailer,
                sku=str(p.get("sku") or p.get("id")),
                name=p.get("name", ""),
                price=price,
                in_stock=bool(p.get("is_in_stock")),
                url=p.get("permalink", ""),
            )
        page += 1
