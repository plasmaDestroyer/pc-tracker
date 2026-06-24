"""Shopify: every store exposes a public /products.json feed."""
from .. import core
from ..core import ProductPrice


def shopify(retailer, base):
    """Yield ProductPrice from a Shopify store's public /products.json."""
    page = 1
    while True:
        data = core._get(f"{base}/products.json?limit=250&page={page}")
        products = data.get("products", [])
        if not products:
            return
        for p in products:
            url = f"{base}/products/{p.get('handle', '')}"
            title = p.get("title", "")
            for v in p.get("variants", []):
                vt = v.get("title", "")
                yield ProductPrice(
                    retailer=retailer,
                    sku=str(v.get("sku") or v.get("id")),
                    name=title if vt in ("", "Default Title") else f"{title} {vt}",
                    price=float(v.get("price") or 0),
                    in_stock=bool(v.get("available")),
                    url=url,
                )
        page += 1
