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
python3 -m pctracker notify            # buy/wait alerts (dry-run; --send to deliver)
python3 -m pctracker run               # full pipeline: collect+catalog+snapshot+notify+report
python3 -m pctracker report            # write report.html (builds + metrics + alerts log)
python3 -m pctracker backup            # snapshot prices.db into backups/
```

Optional interactive dashboard (not on the core path):

```sh
pip install pc-tracker[dash]
streamlit run dashboard/app.py
```

## Alerts & scheduling

`notify` prints alerts by default; `--send` delivers via Telegram and/or email when these
env vars are set (otherwise it stays dry-run):

```
PCTRACKER_TG_TOKEN  PCTRACKER_TG_CHAT                          # Telegram Bot API
PCTRACKER_SMTP_HOST PCTRACKER_SMTP_USER PCTRACKER_SMTP_PASS PCTRACKER_EMAIL_TO   # email
```

Schedule the daily `run` with cron (`deploy/pctracker.cron`) or systemd
(`deploy/pctracker.service` + `.timer`). Alerts de-dup via the `alerts` table (resent only
on a flipped signal, a better BUY price, or after the cooldown).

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
  alerts.py      buy/wait heuristics + Telegram/email senders + dedup
  report.py      stdlib HTML report (cards + bars + sparklines + alerts log)
deploy/          cron + systemd units for the daily run
dashboard/       optional Streamlit + Plotly app (pc-tracker[dash])
```

Config: `catalog.toml` (canonical products + specs), `classes.toml` (component classes),
`builds.toml` (desired builds; each part names a class + optional cheaper `alts`).
Builds default to **TRACK** (show cost + cheapest-ever; buy signal comes from per-part
alerts). Add `target = <rupees>` to a build for build-level BUY/WAIT and let the solver
downgrade to `alts` when over that target. Data lives in `prices.db`.

Adding a source: `probe` the store URL, paste the suggested entry into `SOURCES`
(`core.py`), then `collect`. Bot-protected marketplaces (Amazon/Flipkart) use the optional
`adapters/browser.py` Playwright scaffold (`pip install pc-tracker[browser]`); the core
pipeline never requires it.

Note: outbound scraping needs the environment's network policy to allow the retailer hosts.
If `collect`/`probe` report blocked/0 products, the egress proxy denied those hosts.

Maintenance: add canonical products to `catalog.toml` (with specs) and group them in
`classes.toml`; reference classes from `builds.toml`. Add a retailer by `probe`-ing its URL
and pasting the suggested `SOURCES` entry into `core.py`. Back up weekly with `backup`
(or schedule it). Data-quality guards drop zero/negative prices and warn when a source
returns 0 products. The full roadmap and rationale live in `deep-research-report.md`.
