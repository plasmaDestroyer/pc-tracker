# Buyer Profile

> Read by the `/rig-advisor` skill. It confirms these with you each run and rewrites
> this file when anything changes. Edit freely by hand too.

_Last confirmed: 2026-07-02_

## Current setup
- Laptop: **i9-12900H + RTX 3070 Ti (8GB)**, Arch Linux.
- Display: 1440p — 144Hz (HDMI) + 180Hz (DP); laptop screen as 2nd monitor.
- Dock + external kb/mouse. Desktop would be a permanent desk rig, **not** replacing
  laptop portability.

## Why a desktop (motivation, ranked)
Permanent desk setup · quieter · cooler · upgradeable · enthusiast/fun · long-term
ownership (**5–7 year** machine). Not a performance necessity — the laptop is still strong.

## Usage mix
Gaming · programming/dev · VMs/docker · DS/ML · local-AI experimentation (headroom
wanted, **not AI-first**; mostly cloud ChatGPT/Claude). Overall lean: **B → C**
(balanced → workstation).

## Hard preferences
- Platform: **AM5**. GPU brand: **NVIDIA**.
- VRAM: **≥16GB** (biggest future bottleneck is VRAM, not CPU). **Avoid 8GB.**
- RAM: **32GB min, 64GB ideal** (DDR5).
- Storage: **≥2TB NVMe**.
- Value-focused; **hates bad value**. Fine spending more if it's genuinely meaningful.
- Avoid: 8GB VRAM cards, Alienware/HP Omen/OEM prebuilt tax.
- Prebuilt vs self-build: **whichever is better value** (willing to open the case / upgrade).

## Budget & timing
- Budget: **~₹80k+, flexible** — no hard cap; spend more only if it clearly earns it.
- Stance: **not buying now, opportunistic-only** — no deadline; buy *only* if a real
  deal appears (see pounce rules). **Won't box big-ticket parts** ahead (no buying GPU/RAM
  to sit unused); cheap-parts-ahead also pointless (case/PSU/cooler don't rise from the shortage).
- Timing beliefs: **GPU cycle matters most** (GPU cycle > RAM cycle); RAM/SSD roughly
  flat/slightly down; don't optimize a ₹1k SSD saving while overpaying ₹15k on GPU.
- Watch the used market too.

## Sweet-spot target (aspirational, ~5–7yr rig)
Ryzen 9 9900X-class · RTX 5080-class · 64GB DDR5 · 2TB SSD.

## Builds tracked (in builds.toml)
- **workstation** — 9900X / RTX 5080 / 64GB DDR5 / 2TB NVMe (+ B850 ATX, 850W Gold, ATX airflow case, AK620-class air cooler).
- **value** — 9700X / RTX 5070 / 32GB DDR5 / 2TB NVMe (+ B650 ATX, 650–750W Gold, same case/cooler).

## Trusted retailers
Most: PCPriceTracker, PrimeABGB, MDComputers, Vedant, PCStudio, EliteHubs.
Sometimes: ModX, Volted. Less attractive: Alienware, HP Omen, OEM prebuilts.
_(Live JSON sources currently wired: elitehubs, primeabgb, pcstudio, vishalperipherals, ezpzsolutions.)_

## Standing conclusions
- Desktop <₹1.5L likely a disappointing upgrade; ~₹2L starts feeling genuinely different.
- RTX 5080-class = meaningful jump; 5070-class = nice, not transformative. **5070 = 12GB,
  fails the ≥16GB floor — retarget value build to 5070 Ti (16GB).**
- Buying now: probably no — explore, watch, pounce on a real deal.

## Form factor (resolved 2026-07-02)
- **Desktop, added alongside the laptop** — NOT a new laptop. Reasoning: wants a *second*
  machine, dislikes laptop thermals/noise, doesn't need portability from the new box (laptop
  covers it), and a new laptop pays the full memory-shortage tax with no upgrade path.
  Panther Lake impressive but wrong for these needs + worst-timed.
- Current laptop (i9-12900H + 3070 Ti 8GB) still strong → riding it. 8GB VRAM itch is real
  but mild; bridge with cloud GPU / lower textures, don't pay shortage tax to fix it.

## 2026 memory-shortage context (advising backdrop)
- AI/HBM eating DRAM+NAND+GDDR7 capacity. **RAM, GPU, SSD, motherboards all rising**;
  **CPU is the one part immune** (no DRAM/GDDR in it) and drifts flat-to-down.
- Forecast: no relief in 2026, earliest normalization **~late 2027**. RAM (esp. 64GB) is
  the real blocker → the workstation build waits on RAM, not GPU.
- **Buy the CPU last** (immune, drifts down); **don't rush** the rest during the shock.
- 5070 Ti reportedly being EOL'd → watch its price + stock before it disappears.

## Pounce rules (buy ONLY if one hits)
1. 5070 Ti at/under pre-shortage launch price, or 5080 clearly below ₹1.3L.
2. Used 16GB card (5070 Ti / 5080 / 4080-class) ~30%+ under new, trusted seller — most
   likely "real deal" in a shortage.
3. RAM (64GB DDR5) back near ₹67k — only meaningful once memory eases (~late 2027).
- If none hit: keep riding the laptop. No deadline = no reason to overpay.
