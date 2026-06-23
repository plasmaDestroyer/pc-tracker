# pc-tracker

Track IN PC-part prices → BUY/WAIT. Phase 1: collect prices into sqlite.

```sh
python3 pctracker.py selftest          # offline parse check
python3 pctracker.py collect           # fetch all sources -> prices.db
python3 pctracker.py collect --source elitehubs
```

Stdlib only, no deps. Data in `prices.db`.

Next: more sources, build snapshots, analytics (7d/30d/all-time-low), buy/wait, Telegram alerts, Streamlit dashboard.
