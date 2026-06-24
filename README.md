# pc-tracker

Track IN PC-part prices → BUY/WAIT advice. Stdlib only on the core path (no deps).

```sh
python3 -m pctracker selftest          # offline parse + matching checks
python3 -m pctracker collect           # fetch all sources -> prices.db
python3 -m pctracker collect --source elitehubs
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

Roadmap: more sources (Phase 4); buy/wait heuristics + Telegram/email alerts + scheduler
(Phase 5); dashboard + tests + ops (Phase 6). See `deep-research-report.md`.
