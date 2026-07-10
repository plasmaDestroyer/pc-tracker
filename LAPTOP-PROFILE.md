# Laptop buyer profile

_Read + rewritten by `/laptop-advisor`. Confirm at the top of each run; bump the date on change._

_Last confirmed: 2026-07-10_

The desktop side (`PROFILE.md`) is a **price-timing** tracker. This laptop side is a
**fit-first shortlister** — the criteria ranking below is inverted from the desktop: Linux
compatibility is #1, price is #12 (last). A laptop can be a great deal and still lose.

---

## Current laptop (the thing being replaced)

- **CPU:** Intel Core i9-12900H · **GPU:** NVIDIA RTX 3070 Ti Laptop — gaming/workstation-class.
- **OS:** Arch Linux · KDE Plasma · Wayland · Windows dual-boot · systemd-boot.
- Not short on power — **too much** power for how it's used.

## Pain points (why replace)

- **Battery** — biggest complaint; want all-day, through classes + work, no charger babysitting.
- **Weight** — current is heavy; want something to carry around campus daily.
- **Noise** — dislike constant fans; want quiet during dev.
- **Heat** — H-series + RTX runs hot; want cool most of the time.
- **Linux quirks** — burned a lot of time on NVIDIA / Wayland / hybrid graphics / suspend /
  bootloader / LUKS / Plymouth / mkinitcpio / UKI. Next Linux experience must be **simpler**.
- **Complexity** — now prefers a simple Arch install: no LUKS, no UKI, minimal boot, systemd-boot,
  fewer things to maintain. Same philosophy extends to the hardware.

## Primary workloads

- **Software dev (heavy):** Go, Python, Rust, CLI/Linux tooling, automation, networking, backend.
- **AI / Data Science (important):** Python, Jupyter, ML coursework, Kaggle, DS minor, occasional
  local models. Mostly CPU/RAM-bound.
- **Cybersecurity (important):** VMs, networking, packet analysis, pentest labs → virtualization
  perf + RAM upgradeability matter (QEMU/KVM/virt-manager).
- **Linux (biggest priority):** primary OS, wants it to feel first-class.
- **Productivity:** many browser tabs, VS Code, terminals, PDFs, LaTeX, reports, research.
- **Occasional gaming:** wants to game *sometimes* — NOT "max FPS". Gaming is no longer the goal.

## Wants (qualitative)

- Premium build (aluminium, rigid, no flex, expensive *feel*, not just specs).
- Excellent keyboard (long typing sessions) · great large precise trackpad (near-MacBook).
- Excellent display (high-res, OLED if it doesn't wreck battery, bright, accurate).
- Good speakers / webcam / mic (nice-to-haves).
- Excellent all-day battery · quiet · cool.
- **Strong Linux support** — the single biggest differentiator: suspend, Wi-Fi, Bluetooth, webcam,
  audio, fingerprint, brightness, GPU switching, firmware updates (fwupd/LVFS), kernel compat.
- Minimal Linux headaches — no weeks debugging firmware.
- Virtualization headroom · RAM upgradeability · long-term (several-year) ownership.
- Repairability — not Framework-level required, but SSD/battery replaceable, easy servicing, not glued.
- Consistent thermals (no heavy throttling) · reliable/boring over flashy.

## Don't want

- Gaming-first laptops (thick, RGB, loud, poor battery) unless exceptional value.
- Poor Linux support, proprietary quirks, buggy firmware.
- NVIDIA as a constant problem source again — unless the benefit clearly outweighs it.

## Performance target

- NOT trying to beat the current i9 + 3070 Ti on raw performance.
- Ideal: ~**80–90% of day-to-day performance actually used**, **200% of the usability**.

## Budget & timing

- Comfortable ~**₹1–1.5 lakh**; can stretch higher if the improvement is genuinely worth it.
- Very interested in **Prime Day**, **Republic Day**, and other major Indian sales for value.
- Opportunistic — no hard deadline.

## Brands researched

Lenovo ThinkPad (T14, T14s, X1 Carbon), ThinkBook, Yoga · Dell XPS 14 (latest), XPS 13, Latitude ·
HP EliteBook, OmniBook, Spectre · ASUS Zenbook S 14, Zenbook 14 OLED, ROG Zephyrus G14, TUF A14 ·
Acer Swift · MSI Prestige.

## Ranking criteria (highest → lowest) — these drive the fit weights

1. Linux compatibility
2. Battery life
3. Build quality
4. Keyboard
5. Trackpad
6. Performance for development / VMs / AI
7. Thermals
8. Portability
9. Display
10. Repairability & upgradeability
11. Occasional gaming capability
12. Value for money during Indian sales

_Weights are derived linearly from this order in `pctracker/laptops.py` (`WEIGHTS`): linux=12 … value=1._
