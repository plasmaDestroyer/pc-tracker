# Laptop-Refresh Guide (for a Claude Code agent)

Purpose: keep `laptops.toml` pointed at **currently relevant** laptops with honest, researched
sub-scores and working marketplace price URLs. Run when a new model is worth tracking, a sub-score
looks stale, or a URL 404s. Companion to `/laptop-advisor`.

**You are an agent doing research + proposing edits. PROPOSE, do not auto-apply.** Output paste-ready
TOML the human reviews and applies. After applying, `selftest` + `catalog` must stay green.

Unlike desktop parts (which are price-timing driven), laptops are **fit-first**: the buyer ranks
**Linux compatibility #1, price #12 (last)** — see `LAPTOP-PROFILE.md`. Score for the buyer, not the
spec sheet.

---

## 1. The sub-score schema (0–5 each)

Every `[[laptop]]` carries `scores = { ... }` with these 12 keys — the buyer's ranked criteria.
Weights (linux=12 … value=1) are applied in `pctracker/laptops.py`; you only set the raw 0–5 scores.

| key | criterion (rank) | 0 = / 5 = |
|-----|------------------|-----------|
| `linux` | Linux compat (1) | 5 = suspend/Wi-Fi/GPU-switch/fingerprint/audio/brightness all work OOTB on mainline + LVFS firmware; 0 = needs out-of-tree drivers / broken suspend |
| `battery` | Battery life (2) | 5 = genuine all-day (real-world ~12h+); 0 = <4h |
| `build` | Build quality (3) | 5 = rigid aluminium, no flex, premium; 0 = creaky plastic |
| `keyboard` | Keyboard (4) | 5 = best-in-class typing; 0 = mushy/cramped |
| `trackpad` | Trackpad (5) | 5 = large, precise, great on Linux libinput; 0 = jumpy/small |
| `perf` | Dev/VM/AI perf (6) | 5 = strong sustained multicore + RAM ceiling; 0 = weak/throttled |
| `thermals` | Thermals (7) | 5 = cool + quiet under dev load; 0 = hot + loud |
| `portability` | Portability (8) | 5 = ~1.1kg thin; 0 = >2kg brick |
| `display` | Display (9) | 5 = high-res OLED, bright, accurate; 0 = dim low-res TN |
| `repair` | Repair/upgrade (10) | 5 = replaceable SSD+battery, RAM (rare), easy service; 0 = glued/soldered |
| `gaming` | Occasional gaming (11) | 5 = capable dGPU; 0 = iGPU only. (Low weight — do not inflate.) |
| `value` | Value in IN sales (12) | 5 = excellent ₹ for what you get; 0 = overpriced. (Lowest weight.) |

**Linux is a gate.** If suspend / Wi-Fi / GPU-switching genuinely break on a model, score `linux`
low (≤2) even if everything else is great — the buyer explicitly wants no more firmware weeks.

---

## 2. Trusted sources (cite what you use, with date)

- **Linux compat (most important):** Arch Wiki laptop pages, `linux-hardware.org` probes, the
  LVFS/fwupd device list (firmware updates on Linux), distro forums, ArchWiki/kernel notes for the
  specific Wi-Fi/GPU/audio silicon. NVIDIA-dGPU + Wayland = suspend/hybrid risk → score down.
- **Battery / thermals / build / keyboard / display:** NotebookCheck (measured battery + noise +
  panel data), reputable review outlets. Prefer *measured* numbers over marketing Wh.
- **Repairability:** iFixit teardowns, service manuals (is the SSD/battery replaceable?).
- **Value / price:** current Amazon.in / Flipkart street price for the exact config.

---

## 3. Matching + URL rules

Laptops match raw `price` rows by lowercase substring exactly like desktop parts (`all` must all
appear, `not` none). Pitfalls:
- Use **distinctive model tokens**: `thinkpad t14s`, `zenbook s 14`, `zephyrus g14` — not bare
  `t14` or `14`. Add `not` for adjacent gens/sizes (`gen 4`, `g16`, `xps 13`) and accessories
  (`sleeve`, `case`, `charger`, `dock`, `battery`, `keyboard`).
- **`urls`** = exact product pages, not search results. Amazon: the `/dp/<ASIN>/` URL. Flipkart:
  the URL containing `pid=<id>`. The ASIN/pid becomes the price-history `sku`, so keep it stable.
  Leave `urls = { }` to score-only (fit ranking, no price) until you have a real product URL.
- Verify a keyword set before proposing (Section 4).

---

## 4. Verify match + street price (run locally)

```sh
python3 - <<'PY'
import sqlite3; c=sqlite3.connect('prices.db'); ts=c.execute("select max(ts) from price").fetchone()[0]
def chk(*all_kw, nots=()):
    w=["ts=?","price>0"]; p=[ts]
    for k in all_kw: w.append("lower(name) like ?"); p.append(f"%{k}%")
    for k in nots: w.append("lower(name) not like ?"); p.append(f"%{k}%")
    rows=c.execute("select name,price from price where "+" and ".join(w)+" order by price limit 4",p).fetchall()
    print(all_kw, nots, "->", len(rows)); [print("   ",int(pr),nm[:74]) for nm,pr in rows]
chk("zephyrus g14", nots=("g16","2023"))   # example: what the PC-part stores carry
PY
```
Most premium ultrabooks (ThinkPad/XPS/EliteBook) won't appear here — the PC-part stores don't stock
them. That's expected: they get prices only from the Amazon/Flipkart `urls` you add. Gaming laptops
the stores do carry (Zephyrus/TUF) may match for free.

---

## 5. Output format (paste-ready)

```toml
[[laptop]]
name = "Lenovo ThinkPad T14s Gen 5"     # canonical display name
brand = "Lenovo"
all = ["thinkpad t14s"]                  # distinctive match tokens
not = ["gen 3", "gen 4", "sleeve", "case", "charger", "dock", "battery", "keyboard"]
specs = { cpu = "Ryzen AI 7 PRO 360", gpu = "Radeon 880M (integrated)", vram_gb = 0, ram_gb = 32, ssd_gb = 1024, weight_kg = 1.24, battery_wh = 58, panel = "14in WUXGA IPS" }
scores = { linux = 5, battery = 4, build = 5, keyboard = 5, trackpad = 4, perf = 4, thermals = 4, portability = 4, display = 3, repair = 5, gaming = 2, value = 4 }
urls = { amazon = "https://www.amazon.in/dp/XXXXXXXXXX", flipkart = "https://www.flipkart.com/x?pid=YYYYYYYY" }
```
Also produce a **rationale table**: model | fit-driving scores | Linux status (1 line) | source+date |
street ₹.

---

## 6. Review + verify (human, after applying)

```sh
python3 -m pctracker selftest            # must print ok
python3 -m pctracker laptops             # fetch prices for any new/changed urls (best-effort)
python3 -m pctracker catalog             # re-match listings -> products (incl. laptop rows)
python3 -m pctracker report && xdg-open report.html   # laptop section updates
```
Then `/laptop-advisor` to re-rank. If a laptop shows fit but no price, its `urls` are empty or the
fetch was blocked (Amazon/Flipkart bot-protection — the Playwright fallback needs
`pip install pc-tracker[browser] && playwright install chromium`).

---

## 7. Notes
- Only edit `laptops.toml` — no code changes.
- Keep sub-scores honest and buyer-weighted; don't inflate `gaming`/`value` (lowest weights).
- `ponytail`: smallest change that refreshes the picks. Don't add laptops the user didn't ask for.
