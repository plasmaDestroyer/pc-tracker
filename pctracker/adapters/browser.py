"""Optional headless-browser adapter for bot-protected marketplaces (Amazon.in, Flipkart).

Playwright is NOT a core dependency — it's only imported when one of these adapters runs,
so the stdlib pipeline keeps working without it (`pip install pc-tracker[browser]` to enable).
These are scaffolds: prefer official affiliate/PA APIs when credentials are configured;
fall back to driving a real browser only where a JSON feed isn't available."""
from ..core import ProductPrice  # noqa: F401  (used by concrete impls)


def _require_playwright():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as e:
        raise SystemExit(
            "playwright is required for marketplace scraping: "
            "pip install pc-tracker[browser] && playwright install chromium"
        ) from e
    return sync_playwright


def amazon(retailer, base):
    """Yield ProductPrice from Amazon.in search/product pages (headless)."""
    _require_playwright()
    raise NotImplementedError(
        "amazon adapter: implement search-by-keyword -> parse price/availability. "
        "Prefer the Product Advertising API if credentials are set."
    )
    yield  # pragma: no cover  (keeps this a generator)


def flipkart(retailer, base):
    """Yield ProductPrice from Flipkart listings (headless / affiliate API)."""
    _require_playwright()
    raise NotImplementedError(
        "flipkart adapter: implement listing parse. Prefer the Affiliate API if available."
    )
    yield  # pragma: no cover
