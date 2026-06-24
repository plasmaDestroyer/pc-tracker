# Phase 4 Handoff — live source work (run this on a network-enabled machine)

## Why this exists
Phase 4 ("more sources + robust matching") was built **except** the parts that need live
outbound HTTP. The cloud session that wrote this code runs behind an egress proxy whose
policy **denied every retailer host** (403 on CONNECT) — including the three existing
sources. So all scraper code, rate-limiting, retry/backoff, endpoint discovery, and the
optional browser scaffold are in place and unit-tested offline, but **no live request has
ever succeeded here**. This document is for a local Claude Code (or you) running where the
retailer domains are reachable.

Verify you actually have network first:
```sh
python3 -m pctracker probe https://elitehubs.com
# expect: [ok] https://elitehubs.com -> shopify (sample N)
# if you get [blocked], your environment also denies the host — fix networking first.
```

## What's already done (don't redo)
- `pctracker/net.py` — per-domain rate limit (1 req/s) + exponential backoff; **never retries
  403/407/tunnel policy denials** (reports them). All HTTP goes through `core._get → net.get_json`.
- `pctracker/discover.py` + `probe` CLI — given a base URL, finds a Shopify `/products.json`
  or WooCommerce Store API and prints a ready-to-paste `SOURCES` entry.
- `pctracker/core.py::collect()` — isolates per-source failures, warns on 0 products.
- `pctracker/adapters/{shopify,woocommerce}.py` — working JSON adapters.
- `pctracker/adapters/browser.py` — **scaffold** for Amazon/Flipkart (raises NotImplementedError),
  behind an optional `playwright` import (`pip install pc-tracker[browser]`).
- `catalog.toml` matching + `product_override` table for fixing mis-maps.

## What remains (all network-dependent)

### 1. Re-verify the existing three sources
Sites change their platform/markup. Confirm shape is unchanged:
```sh
python3 -m pctracker probe https://elitehubs.com https://www.primeabgb.com https://www.pcstudio.in
python3 -m pctracker collect           # should print a non-zero count, no WARN lines
```
If a `probe` reports `[none]`, that store changed platforms — write/adjust an adapter.

### 2. Add MDComputers, Vedant, XRGamers (and any others)
These could not be reached to confirm their platform. Discover and wire each:
```sh
python3 -m pctracker probe https://mdcomputers.in https://www.vedantcomputers.com https://www.xrgamers.in
```
- For each `[ok]` result, paste the suggested line into `SOURCES` in `pctracker/core.py`
  (set a sensible `trust` 0–100 — it breaks price ties in the solver).
- If a store is `[none]` (neither Shopify nor Woo JSON), it needs a custom adapter:
  add `pctracker/adapters/<name>.py` returning `ProductPrice` records, register it in
  `pctracker/adapters/__init__.py::COLLECTORS`, and give its `SOURCES` entry that `type`.
- Re-run `collect`, then sanity-check counts per source.

### 3. Amazon.in / Flipkart (bot-protected — optional)
Two routes, prefer the first:
- **Official APIs:** Amazon Product Advertising API / Flipkart Affiliate API. If you have
  credentials, implement config-driven adapters (read keys from env) — far more stable than
  scraping. Wire into `COLLECTORS`.
- **Headless browser:** flesh out `pctracker/adapters/browser.py::{amazon,flipkart}` using
  Playwright (`pip install pc-tracker[browser] && playwright install chromium`). Search by
  the product keywords, parse price + availability, yield `ProductPrice`. Keep it behind the
  optional import so the core pipeline still runs without Playwright. Respect robots.txt and
  keep the 1 req/s throttle.

### 4. PCPriceTracker discovery spike
No public API. In a browser, open the network tab and look for JSON/GraphQL XHRs or an
embedded `__NEXT_DATA__`/`__NUXT__` blob on category/product pages. If you find a stable
endpoint, add a `discover.py`-style adapter; otherwise fall back to HTML parsing (this is
the one place you may need an HTML parser — keep it isolated, the rest stays stdlib-JSON).

### 5. Tune matching once real data flows
Raw listing names are messy; the catalog match needs eyeballing:
```sh
python3 -m pctracker collect && python3 -m pctracker catalog
```
- Check the `matched/listings` ratio printed by `catalog`. Open `report.html` and scan the
  product metrics table for wrong picks (e.g. a 5070 Ti matched as a 5070).
- Fix by tightening `all`/`not` keywords in `catalog.toml`, or force a specific listing with
  a row in `product_override (retailer, sku, product_name)`.
- Add new canonical products to `catalog.toml` (with `specs` — socket/tdp/length/ddr/etc.,
  which the solver's compatibility rules use), group them in `classes.toml`, and reference
  the classes from `builds.toml`.

## Acceptance criteria
- `python3 -m pctracker selftest` stays green (offline; run after every change).
- `collect` returns non-zero for every configured source, no `WARN ... 0 products`.
- `catalog` matches a high fraction of the parts your builds need; spot-checked picks correct.
- `solve` produces compatible, cheapest builds; `notify` (dry-run) emits sane alerts.
- New specs added for any new parts so `compat.py` rules actually fire.

## Gotchas
- **Policy denials are not bugs to retry.** A `[blocked]` probe or repeated 403 means the host
  is disallowed by *your* network/egress — fix the environment, don't loop.
- **Proxy/CA:** if you're also behind a TLS-terminating proxy, point `SSL_CERT_FILE` /
  `REQUESTS_CA_BUNDLE` at its CA bundle; never disable verification.
- **Rate limits / bans:** keep `net.MIN_INTERVAL` ≥ 1s; back off harder if a store starts
  returning 429/403. Cache aggressively during development.
- **Don't add core dependencies.** Keep the `collect→catalog→snapshot→solve→notify→report`
  path stdlib-only; anything heavier (Playwright, an HTML parser) goes behind an optional
  import + a `pyproject.toml` extra, like `adapters/browser.py` already does.

## Files you'll touch
- `pctracker/core.py` (`SOURCES`), `pctracker/adapters/` (new adapters + registry),
  `catalog.toml`, `classes.toml`, `builds.toml`, and `product_override` rows in the DB.
- Probably **not** `solver.py` / `compat.py` / `analytics.py` / `alerts.py` — those are
  source-agnostic and finished.
