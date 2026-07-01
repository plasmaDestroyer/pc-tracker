# Part-Refresh Guide (for a Claude Code agent)

Purpose: keep `catalog.toml` / `classes.toml` / `builds.toml` pointed at **currently
good, in-stock** parts without hardcoding stale models. Run this periodically (e.g.
monthly, or when a new GPU/CPU gen launches).

**You are an agent doing research + proposing edits. PROPOSE, do not auto-apply.**
Output a diff/patch the human reviews and applies. After applying, `selftest`,
`catalog`, and `solve` must stay green.

---

## 0. How to run

User invokes you (Claude Code, web-enabled) with this file. You:
1. Read the current builds + tracked models (`builds.toml`, `catalog.toml`, `classes.toml`).
2. Check what's actually in stock locally (Section 4).
3. Research current best parts per slot from the trusted sources (Section 2–3).
4. Emit paste-ready TOML proposals (Section 5) + a short rationale table with source
   links + dates. Flag anything discontinued/superseded.
5. Human reviews, applies wanted entries, runs Section 6 checks.

---

## 1. Builds and target tiers

Two builds (AM5, 5–7 yr horizon, value-focused). Each slot = a class in `classes.toml`,
referenced by `builds.toml`, whose members are canonical products in `catalog.toml`.

| slot   | workstation tier            | value tier                  |
|--------|-----------------------------|-----------------------------|
| cpu    | Ryzen 9 9900X-class (AM5)   | Ryzen 7 9700X-class (AM5)   |
| gpu    | RTX 5080-class (alt: 5070)  | RTX 5070-class              |
| ram    | 64GB DDR5 (2×32)            | 32GB DDR5 (2×16)            |
| ssd    | 2TB NVMe Gen4               | 2TB NVMe Gen4               |
| mb     | B850 ATX (good VRM)         | B650 ATX (good VRM)         |
| psu    | 850W, tier ≥ B, ATX         | 650W, tier ≥ B, ATX         |
| case   | ATX airflow                 | ATX airflow                 |
| cooler | AM5 air, TDP ≥ 120W         | AM5 air, TDP ≥ 65W          |

Tiers can change (new gens). Update the table if the user's intent shifts.

---

## 2. Trusted sources (consult these, cite what you use)

- **GPU / CPU**: TechPowerUp GPU & CPU databases (specs + relative performance),
  Tom's Hardware GPU/CPU hierarchy. Pick by performance tier + price/perf.
- **PSU**: SPL (psutierlist.org), Cultists Network, ZTT/Zach's Tech Turf, Flow
  (github.com/flowidright/psutierlist). Use the **tier**, not marketing.
- **Motherboard (VRM/quality)**: maintained AM5 VRM comparison spreadsheets, LTT
  forum VRM tier list, Tom's best-motherboards.
- **Cooler / Case / general build sanity**: LTT Labs (tested data), LTT forums
  (build suggestions), Tom's best-X.

Prefer primary/maintained sources. Note the source URL + date next to each pick.

---

## 3. Selection rules

- Pick **1 primary** per slot + **1–2 cheaper alts** (for `gpu`/where downgrade makes
  sense). Alts go in `builds.toml` `alts = [...]`; the solver uses them only when the
  primary is over the build target.
- **Quality gates** (reject if fails): PSU tier ≥ B; motherboard VRM adequate for the
  CPU; cooler rated TDP ≥ the build's CPU TDP; PSU wattage ≥ (CPU+GPU TDP) × 1.5.
- **Currency**: reject discontinued / superseded / EOL parts. Prefer current-gen.
- **In stock locally**: only propose models that actually appear in `prices.db`
  (Section 4) — otherwise the tracker can't price them. If a clearly-better part isn't
  stocked at our sources, note it as a comment but don't add it.
- **Perf scores (GPU/CPU `perf` spec)**: these drive the ₹/perf value ranking and are
  currently rough seeds. Set them to a **real relative-performance number** from
  TechPowerUp's "Relative Performance" or Tom's GPU/CPU hierarchy, on one consistent
  scale per category (e.g. the build's flagship = 100, others scaled to it; rasterised
  gaming perf for GPUs, multi-core for CPUs unless the buyer is gaming-first). Always
  refresh `perf` when you touch a GPU/CPU, and cite the source + date.

### Matching pitfalls (IMPORTANT — learned the hard way)
Listings are matched by lowercase substring (`all` must all appear, `not` none).
- Use **distinctive model tokens**, not generic ones. Bad: `cabinet` (matched a *fan*),
  `b650` (matched a *PSU* named "650W B650"), `5070` (matched a 5060 whose SKU was
  `…195070N`). Good: `h5 flow`, `b650 eagle`, `rtx 5070`, `rm850e`, `ak620`.
- Anchor GPU/CPU with the family word: `rtx 5080`, `ryzen 9 9900x` (not bare numbers).
- Add `not` filters for collisions (`laptop`, `prebuilt`, `build`, `ti` only as a full
  token like `5070 ti`, etc.).
- After choosing keywords, verify they match the intended model and nothing weird
  (Section 4 query).

---

## 4. Verify in-stock + keyword sanity (run locally)

For each candidate, check it matches real listings and how cheap:
```sh
python3 - <<'PY'
import sqlite3; c=sqlite3.connect('prices.db'); ts=c.execute("select max(ts) from price").fetchone()[0]
def chk(*all_kw, nots=()):
    w=["ts=?","in_stock=1","price>0"]; p=[ts]
    for k in all_kw: w.append("lower(name) like ?"); p.append(f"%{k}%")
    for k in nots: w.append("lower(name) not like ?"); p.append(f"%{k}%")
    n,mn=c.execute("select count(*),min(price) from price where "+" and ".join(w),p).fetchone()
    ex=c.execute("select name,price from price where "+" and ".join(w)+" order by price limit 3",p).fetchall()
    print(all_kw, nots, "->", n, int(mn or 0)); [print("   ",int(pr),nm[:70]) for nm,pr in ex]
chk("h5 flow")          # example
chk("rtx 5080", nots=("laptop","build"))
PY
```
Pick the keyword set that returns the intended model(s) with a sane cheapest price.
Discover a category's listings/URLs with `python3 -m pctracker probe <store-url>` if needed.

---

## 5. Output format (paste-ready)

For every changed/added part, emit three blocks. **Specs MUST use these exact field
names** (consumed by `pctracker/compat.py`); include only the fields that apply:

| category | required specs fields |
|----------|-----------------------|
| cpu    | `socket`, `ddr`, `tdp`, `perf` (relative score, higher=faster; for ₹/perf value) |
| mb     | `socket`, `ddr`, `form` (itx/matx/atx) |
| ram    | `ddr`, `capacity_gb` |
| gpu    | `tdp`, `length_mm`, `perf` (relative score, higher=faster; for ₹/perf value) |
| ssd    | `interface`, `capacity_gb` |
| psu    | `watt`, `form` (atx/sfx) |
| case   | `form`, `gpu_max_mm`, `cooler_max_mm`, `psu_form` |
| cooler | `sockets` (list), `tdp`, `height_mm` |

**catalog.toml** (one per model):
```toml
[[product]]
name = "Gigabyte B850 Eagle"        # canonical display name
category = "mb"
brand = "Gigabyte"
all = ["b850 eagle"]                 # distinctive match tokens
not = ["laptop"]
specs = { socket = "AM5", ddr = "DDR5", form = "atx" }
```
**classes.toml** (group; usually 1 member, more if interchangeable):
```toml
[[class]]
id = "mb-b850-atx"
category = "mb"
products = ["Gigabyte B850 Eagle"]
```
**builds.toml** (slot references the class; keep `all`/`not` for the keyword snapshot path):
```toml
[builds.workstation.parts.mb]
class = "mb-b850-atx"
all = ["b850 eagle"]
not = ["laptop"]
# gpu example with downgrade fallback:
# [builds.workstation.parts.gpu]
# class = "gpu-5080"
# alts = ["gpu-5070"]
```
Also produce a **rationale table**: model | slot | why | source link | date | in-stock min ₹.

---

## 6. Review + verify (human, after applying)

```sh
python3 -m pctracker selftest            # must print ok
python3 -m pctracker catalog             # re-match listings -> products
python3 -m pctracker solve               # builds resolve, compat passes, sane totals
python3 -m pctracker report && xdg-open report.html
```
If `solve` shows a slot as `-- no candidate`, the keyword didn't match an in-stock
listing → fix tokens (Section 4) or pick a stocked model.

---

## 7. Notes
- Don't touch code — only the three TOML files.
- Keep specs honest; the solver trusts them (a wrong `watt`/`socket` = wrong build).
- `ponytail`: smallest change that refreshes the picks. Don't add slots/builds the
  user didn't ask for.
