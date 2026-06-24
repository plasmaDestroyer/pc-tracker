# pc-tracker

Track IN PC-part prices → BUY/WAIT advice. Stdlib only on the core path (no deps).

```sh
python3 -m pctracker selftest          # offline parse + matching checks
python3 -m pctracker collect           # fetch all sources -> prices.db
python3 -m pctracker collect --source elitehubs
python3 -m pctracker probe https://mdcomputers.in   # discover a new store's JSON endpoint
python3 -m pctracker catalog           # map listings -> canonical products, build history
python3 -m pctracker snapshot          # evaluate builds (keyword), record a snapshot
python3 -m pctracker solve             # compatibility-aware cheapest build per template
python3 -m pctracker report            # write report.html (builds + price metrics)
```

## Layout

```
pctracker/
  core.py        sources, HTTP, collect()
  db.py          sqlite schema + migration
  adapters/      shopify, woocommerce
  catalog.py     raw listings -> canonical products (catalog.toml), price history
  net.py         rate-limited HTTP + retry/backoff (skips egress-policy denials)
  discover.py    probe a store base URL -> adapter type + SOURCES entry
  analytics.py   7/30/90d avg, all-time-low, z-score, trend
  builds.py      build evaluation + snapshot (keyword matching)
  classes.py     component-class taxonomy (classes.toml)
  compat.py      compatibility rules (socket/ddr/power/form-factor)
  solver.py      cost-minimizing, compatibility-aware build solver
  report.py      stdlib HTML report
```

Config: `catalog.toml` (canonical products + specs), `classes.toml` (component classes),
`builds.toml` (desired builds; each part names a class + optional cheaper `alts`).
Data lives in `prices.db`.

Adding a source: `probe` the store URL, paste the suggested entry into `SOURCES`
(`core.py`), then `collect`. Bot-protected marketplaces (Amazon/Flipkart) use the optional
`adapters/browser.py` Playwright scaffold (`pip install pc-tracker[browser]`); the core
pipeline never requires it.

Note: outbound scraping needs the environment's network policy to allow the retailer hosts.
If `collect`/`probe` report blocked/0 products, the egress proxy denied those hosts.

Roadmap: buy/wait heuristics + Telegram/email alerts + scheduler (Phase 5); dashboard +
tests + ops (Phase 6). See `deep-research-report.md`.
