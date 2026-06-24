# Executive Summary  
We propose a self-updating **“Indian PCPartPicker + advisor”** tool that aggregates component prices from leading Indian retailers and PCPriceTracker, validates build compatibility, and recommends optimal system configurations.  The tool will track all key parts (CPU, GPU, MB, RAM, SSD/HDD, PSU, case, cooler, fans, monitor, UPS, etc.), compute build costs, and alert the user when deals or target prices are met.  It combines a structured database model (components, price histories, build templates) with analytics (price trends, budget targets) and automated alerts (Telegram/email) to guide purchase timing.  We integrate multiple data sources (PCPriceTracker and top Indian e-tailers) via APIs or scrapers, normalize components into equivalence classes, enforce compatibility rules (socket, power, form-factor), and use optimization logic to find the lowest-cost valid build under user constraints. 

# Scope and Product Definition  
- **Purpose:** Personal PC build advisor for Indian market, tracking *full-system* builds (all component categories) and advising when to buy or wait. It is **self-sustaining** (runs on schedule), **multi-source** (combines several retailers), and **user-defined** (supports custom build templates).  
- **Components Covered:** CPU, Motherboard, GPU, RAM, SSD/HDD, PSU, Case, Cooler, Fans, Monitor, UPS (plus optional peripherals).  
- **Market Focus:** Indian e-commerce – prices in INR, major Indian retailers, PCPriceTracker aggregator.  
- **User Goals:** Maximize value for money, ensure long-term relevance, and avoid obsolescence. Example target thresholds (placeholders): **RTX 5080** ~₹85,000 (cards start ~₹1.07L), **Ryzen 9 9900X** ~₹38,000 (currently ~₹42k), **64GB DDR5** ~₹13,000 (currently ~₹25k), **2TB SSD** ~₹8,000 (global ~$109).  
- **Result:** Users get a consolidated view of best builds, real-time price monitoring, and actionable buy/wait advice with alerts.

# Retailers and Data Sources  
We aggregate data from Indian specialty stores and marketplaces. Key sources (prioritized by reliability and coverage) include:  

| **Source**           | **Type**        | **Access Method**                        | **Notes**                                                |
|----------------------|-----------------|------------------------------------------|----------------------------------------------------------|
| **PCPriceTracker** | Aggregator (all categories) | Internal API/JSON (if accessible) *or* HTML        | Daily-updated price history (source for many parts).  No public API; attempt to reverse-engineer internal endpoints or scrape.  |
| **PrimeABGB**        | Retailer        | HTML Scraping                            | Well-known PC store; broad inventory.                    |
| **MDComputers**      | Retailer        | HTML Scraping                            | Trusted PC hardware store.               |
| **Vedant Computers** | Retailer        | HTML Scraping                            | Popular component seller.                |
| **PCStudio**         | Retailer        | HTML Scraping                            | Decent store (price slightly higher).                    |
| **EliteHubs**        | Retailer        | HTML Scraping                            | Often competitive prices; mixed service reviews.         |
| **XRGamers**         | Retailer        | HTML Scraping                            | Physical chain with online presence; optional.           |
| **Amazon.in**        | Marketplace     | Product Advertising API* / HTML Scraping | Large selection; use Amazon PA API if available or scrape. |
| **Flipkart**        | Marketplace     | Affiliate API* / HTML Scraping           | Use Flipkart Affiliate API if possible; else scrape.    |

> *API access:* We will attempt to use official APIs where possible. For example, Flipkart and Amazon offer affiliate/product APIs (as noted by PCPriceTracker’s author). If obtained, these can reliably fetch price/data. For all others (including PCPriceTracker, which has no public API), we rely on controlled HTML scraping with proper respect for robots.txt, rate-limiting, and caching.  

**API/Endpoint Discovery Plan:** Use browser devtools or network sniffing on PCPriceTracker to detect any JSON/GraphQL endpoints or embedded data (e.g. `__NEXT_DATA__`). Check for affiliate API credentials for Amazon/Flipkart. Fallback to HTTP scraping with robust CSS/XPath selectors. Example strategy: attempt PCPriceTracker internal calls (if site uses e.g. `api.js?`), else gather data by scraping retailers directly. 

# Data Model (SQLite Schema)  
We design a normalized SQLite schema for local data persistence. Core tables include:

| **Table**            | **Key Columns/Fields**                                 | **Description**                             |
|----------------------|--------------------------------------------------------|---------------------------------------------|
| **retailers**        | `id`, `name`, `base_url`, `trust_score`                | Metadata for each source (name, URL, reliability rating). |
| **products**         | `id`, `name`, `category`, `brand`, `specs_json`, `class_id` | Canonical component entries (e.g. CPU models). `specs_json` stores key attributes (socket, wattage, dimensions, etc.). Links to a component class. |
| **component_classes**| `id`, `category`, `name`, `criteria`                   | Groups of equivalent parts (e.g. “High-end B850 MB”). `criteria` describes the class (e.g. socket=AM5). |
| **price_points**     | `id`, `product_id`, `retailer_id`, `price`, `currency`, `in_stock`, `date` | Historical price log for each product/store per date. |
| **build_templates**  | `id`, `name`, `description`, `target_budget`           | Saved build definitions (e.g. “Workstation”). May reference desired classes. |
| **build_components** | `build_id`, `component_class_id`, `quantity`           | Required component classes for each build template (one row per category). |
| **build_snapshots**  | `id`, `build_id`, `date`, `total_price`, `details_json` | Calculated build cost on a given date. `details_json` holds breakdown (product IDs and their prices). |
| **alerts**           | `id`, `type`, `target_id`, `condition`, `last_sent`    | Tracks triggered alerts (e.g. new low). Helps avoid duplicates. |

For example, `build_snapshots` might record that on 2026-06-20, the “Workstation” build cost ₹190,432, with details listing each part and retailer price. (We can display a **Build Snapshot** table row as an example.)

```mermaid
erDiagram
    RETAILERS ||--o{ PRICE_POINTS : "sells"
    PRODUCTS   ||--o{ PRICE_POINTS : "priced at"
    PRODUCTS   ||--o{ BUILD_COMPONENTS : "used in"
    BUILD_TEMPLATES ||--o{ BUILD_COMPONENTS : "requires"
    BUILD_TEMPLATES ||--o{ BUILD_SNAPSHOTS : "snapshot of"
    PRICE_POINTS ||--o{ BUILD_SNAPSHOTS : "component in build"
    COMPONENT_CLASSES ||--o{ PRODUCTS : "classifies"
    COMPONENT_CLASSES ||--o{ BUILD_COMPONENTS : "chosen by"
```

# Component-Class Taxonomy and Equivalence  
We group similar components into **classes** for flexible substitution. This lets the solver swap equivalent parts when optimizing. Examples:  
- **CPU Classes:** “High-End Ryzen9/Intel-i9” (includes Ryzen 9 9900X, Intel Core i9-14900K, etc.); “Midrange Ryzen7/i7”; “Budget Ryzen5/i5”.  
- **GPU Classes:** By performance tier (e.g. “RTX 5080-class” = {NVIDIA RTX 5080 16GB, RTX 5070 Ti 12GB}, “RTX 5070-class” includes non-Ti models, etc.).  
- **Motherboards:** Classes by chipset and form-factor (e.g. “High-End B850 ATX” covers MSI B850 Tomahawk, Gigabyte B850 Aorus Elite, ASUS TUF B850-Plus).  
- **RAM Kits:** By capacity and speed (16GB DDR5 kits, 32GB kits, 64GB kits).  
- **PSU:** By tier and wattage (Tier-A 850W, Tier-A 750W, etc.).  
- **Cases:** “Airflow Mid-Tower”, “Compact SFF”, etc.  
- **Storage:** “2TB NVMe SSD”, “4TB SATA SSD”, etc.  

Each class is defined by criteria (e.g. `category=GPU AND tier=5080-class`). The tool can then pick any model in that class. For instance, if RTX 5080 is too expensive, it could substitute an RTX 5070 Ti (next-lower class) and recompute.

# Compatibility Rules  
The tool enforces standard PC compatibility constraints to avoid invalid builds:  

- **CPU ↔ Motherboard:** Socket must match (e.g. AM5 CPU on AM5 MB). Chipset compatibility (newer CPUs require updated BIOS on older chipsets). TDP alignment (MB VRMs must handle CPU TDP).  
- **Motherboard ↔ RAM:** DDR type must match (DDR5 vs DDR4), and maximum capacity/speed not exceeded.  
- **Motherboard ↔ Case:** MB form factor (ATX/mATX/ITX) must fit case. Back-panel cutouts aligned by form factor.  
- **CPU Cooler ↔ CPU/Motherboard:** Cooler must support the CPU socket. Cooler TDP rating ≥ CPU TDP. For AIOs, ensure MB has required header.  
- **Case ↔ Cooler:** Cooler height (air cooler) or radiator size (AIO) must fit within case specifications.  
- **GPU ↔ Case:** GPU length must be ≤ case GPU clearance. Also case width (slot count) must accommodate the card’s slot size.  
- **GPU ↔ PSU:** PSU wattage ≥ GPU+CPU combined power + headroom. PSU must provide required PCIe 6/8-pin connectors for the GPU. We assume common connectors for top GPUs (two 8-pin, etc).  
- **PSU ↔ Case:** PSU form factor (ATX/SFX) must match case support.  
- **Misc:** Ensure the build has enough drive slots (M.2/SATA) if user cares, but typically skipped for simplicity.  

These rules are encoded in the solver logic. For example, when pairing a CPU and MB, the tool checks `cpu.socket == mb.socket` and (if we track it) that `mb.chipset` supports that CPU. Incompatible combos are pruned.

# Build Solver Algorithm  
To find optimal builds, we treat it as a constrained cost-minimization problem. A simple approach:  

1. **Input:** A build template specifying required component classes (e.g. CPU: Ryzen9-class, GPU: 5080-class, etc), plus user budget if any.  
2. **Candidate Selection:** For each class, fetch all available products that meet compatibility so far and sort by price.  
3. **Search:** Use backtracking or heuristic search: pick the cheapest CPU, MB that matches socket, cheapest GPU, etc. If constraints fail (e.g. power), backtrack and try next option.  
4. **Alternative Swap:** If the total exceeds budget or fails, try next cheaper class alternative. E.g., if RTX 5080 is too costly, downgrade GPU class to RTX 5070 or RTX 5060 Ti and solve again.  
5. **Objective:** Minimize total price (`∑ price_i`). Optionally maximize a simple performance score.  

Because categories are limited (one per CPU, GPU, etc.), an exhaustive or greedy search is feasible. The solver will also respect **component-class equivalence** (so it can substitute different models from the same class interchangeably). The result is the cheapest valid build meeting all rules.  

# Pricing Analytics and Metrics  
We compute rich time-series metrics for every product and build:  

- **Current Price:** Latest scraped price for each product.  
- **Historical Averages:** 7-day, 30-day, 90-day moving averages of price (to smooth spikes).  
- **All-Time Low:** The minimum recorded price (across history).  
- **Price Z-Score:** Statistical deviation of current price from long-term mean (e.g. (current − mean)/stddev). Flags unusually low prices.  
- **Trend Indicators:** e.g. price change (%) vs. 7-day average, or slope of price over last N days.  
- **Contribution:** For builds, percentage share of total cost per component (e.g. “GPU = 50% of build cost”).  
- **Volume/Availability:** (Optional) Track stock status changes.  

All price data are stored historically, so we can plot **price trend charts** similar to PCPartPicker’s graphs. For example, each component page can show a Plotly time-series of past prices and the running average. These metrics feed the advisor logic below.  

# Buy/Wait Heuristics  
We use rule-based triggers to generate buy/wait suggestions:  

- **Buy Signal:** If a product’s current price is significantly below its recent average or near its all-time low. For instance, “RTX5080 ≤ 90% of 30-day average” or “new 52-week low” triggers a buy alert. Similarly, if the total build cost falls below the user’s target budget (e.g. ₹195k target, current ₹190k), that’s a buy signal.  
- **Wait Signal:** If prices are trending upward or above thresholds. E.g. “current > 110% of 30-day avg” or “price z-score > +1.5” suggests waiting. Also, if the price is above a psychological price cap, advise against buying.  
- **Neutral / Monitor:** If changes are small, no alert; continue tracking.  

Typical thresholds (tunable): 10% deviations or ±2 standard deviations trigger alerts. These can be adjusted per component category. For example:  

- Trigger **BUY** alert when: `current_price < (avg_30d * 0.9)` or `current_price <= all_time_low`.  
- Trigger **WAIT** alert when: `current_price > (avg_30d * 1.1)` or a consistent uptrend is detected.  
- Always notify on major events (stock restock at low price, flash sale, etc.).  

These heuristics will be refined based on experience. The tool logs all prices, so we can back-test alert rules to balance missed deals vs. false alarms.  

# Alerts and Notifications  
Alerts are pushed via **Telegram** (user’s choice) and optionally email. Each alert includes the component or build name, current price, retailer, and context. Example messages:

- **Product Deal Alert:**  
  > `🚨 *Deal Alert*: NVIDIA RTX 5080 – ₹82,345 at PrimeABGB (down 12% vs 1w ago). [Buy Now: Link]`  

- **Build Under Budget:**  
  > `🌟 *Build Update*: “Workstation” total ₹190,432 (target ₹195,000). Cheapest components selected. [View Details]`  

- **Price Spike Warning:**  
  > `⚠️ *Price Alert*: Ryzen 9 9900X – ₹44,900 at MDComputers (up 15% in 2w). Consider delaying purchase.`  

Each alert is concise, using markdown for bold/italic, and emojis for emphasis. The tool avoids spam by only sending when thresholds are crossed. A weekly summary could also be sent.  

# Scraping and Integration Strategy  
- **API-First:** Attempt to use APIs or structured feeds when available. This includes PCPriceTracker’s data endpoints (if discovered) or official APIs for Amazon/Flipkart.  
- **Modular Adapters:** Implement a scraper adapter for each source. For example, a `PrimeABGBAdapter` that fetches product pages or category pages and parses them. Each adapter returns normalized records `(product_sku, price, stock, retailer)`.  
- **HTML Fallback:** If no API, use `requests`/`aiohttp` + `BeautifulSoup` or similar. Rotate user-agent strings and limit request rate (e.g. 1 request/sec per domain).  
- **Bot Protection:** For sites with Cloudflare or heavy JS, consider using headless browsers (Playwright/Selenium) or services like Puppeteer if needed. Cache results aggressively to avoid repeated loads.  
- **Error Handling:** Implement retries with backoff on failures. Log scraping errors and notify if a source fails persistently.  
- **Data Quality:** Use fuzzy matching (e.g. Levenshtein) to align scraped product names to our canonical `products` table. Validate prices (e.g. ignore obvious zeroes).  
- **Scheduling:** Run scrapes on a daily cron (off-peak hours). Optionally, fetch price drops more frequently for hot items (using PCPriceTracker for those).  

# Database (SQLite) Choice and Schema  
We use **SQLite** for its simplicity and zero-ops maintenance. It easily handles a few million price records locally and is file-based (easy backup and portability). Key points:  

- **Schema:** As above (products, price_points, builds, etc.). Use indices on `(product_id, date)` and `(build_id, date)` for fast lookups.  
- **Retention:** Keep full history by default (no strict purge). Periodically archive old data (e.g. compress or export >2yr-old data) if size grows. SQLite can hold years of daily prices.  
- **Concurrency:** As a single-user tool, SQLite suffices. If needed, a more robust DB (Postgres) can be swapped later.  
- **Schema Table Example:**

  | Table              | Fields (Example)                                      |
  |--------------------|-------------------------------------------------------|
  | **retailers**      | id (PK), name, trust_score (0–100), base_url          |
  | **products**       | id (PK), name, category, brand, specs_json (JSON), class_id (FK) |
  | **component_classes** | id (PK), name, category, description              |
  | **price_points**   | id (PK), product_id (FK), retailer_id (FK), price (INT), currency (TEXT), in_stock (BOOL), date (DATE) |
  | **build_templates** | id (PK), name, description, target_budget (INT)      |
  | **build_components** | build_id (FK), component_class_id (FK), quantity    |
  | **build_snapshots** | id (PK), build_id (FK), date (DATE), total_price, breakdown_json |
  | **alerts**          | id (PK), item_type (product/build), item_id, alert_type, last_sent (DATE) |

  For example, a row in `build_snapshots` might be (`id=123`, `build_id=1`, `date=2026-06-24`, `total_price=190432`, `breakdown_json = {"9900X": 38950, "RTX5080": 82345, ...}`).

# Scheduler and Operations  
- **Automation:** Use a cron job (or systemd timer) to run the entire pipeline daily. For example, at 2 AM: run scrapers, update DB, run solver, compute analytics, send alerts, and update dashboard data.  
- **Error Handling:** Log all steps. On failure (e.g. a scraper crashes), send an error alert. Use `try/except` around each data source.  
- **Monitoring:** Optionally integrate with a local monitoring service. Send “heartbeat” pings or status updates to ensure the pipeline ran.  
- **Backup:** Periodically copy the SQLite file (e.g. weekly) to avoid data loss. Keep incremental backups of schema changes.

# Dashboard and UI  
We recommend a lightweight web dashboard (e.g. using Streamlit or Flask + Plotly) to visualize data:  
- **Pages/Views:**  
  - *Build Overview:* List saved builds and current total cost, with color-coded status (under/over budget).  
  - *Build Details:* For each build, show a timeline chart (Plotly) of total cost vs. time, and a bar chart breakdown of component costs.  
  - *Product Explorer:* Search products by name; show price history charts and stats (current price, low).  
  - *Alerts Log:* History of recent alerts sent.  
  - *Settings:* Edit build templates, price targets, API keys, etc.  
- **Charts:** Use Plotly for interactive charts. E.g. a line chart of price vs. date for each component (with hover tooltips), pie/bar charts for cost breakdown, sparkline trends.  
- **Mermaid Diagrams:** Include an ER diagram (as above) and a Gantt timeline (below) in docs or dev notes. For example:

```mermaid
gantt
    title Implementation Roadmap
    dateFormat  YYYY-MM-DD
    section Phase 1
    Data Collection & DB Setup    :done, 2026-07-01, 14d
    Product Catalog & Scrapers    :done, 2026-07-15, 10d
    section Phase 2
    Price Analytics & Alerts      :active, 2026-07-25, 20d
    Build Solver Logic            :active, 2026-07-25, 20d
    section Phase 3
    Dashboard & Visualization     : 2026-08-15, 15d
    Alerts Integration (Telegram) : 2026-08-15, 5d
    section Phase 4
    Testing & Refinement          : 2026-09-01, 10d
    Documentation & Release Prep  : 2026-09-11, 5d
```

# Testing and Validation  
- **Unit Tests:** Validate compatibility rules (e.g. known CPU/MB combos), price parsing logic, and data transformations.  
- **Integration Tests:** Use recorded HTML snapshots (VCR-like) to test scrapers against expected output. If retailer site changes, tests will fail, triggering updates.  
- **Build Solver Tests:** Create sample builds with expected optimal results. For example, assert that under a fixed database of prices, the solver picks the cheapest GPU available.  
- **Alert Tests:** Simulate price histories to confirm buy/wait logic triggers correctly.  
- **Monitoring Data Quality:** Alerts on improbable values (e.g. negative price, zero stock). Compare aggregate changes (e.g. “raw count of products scraped” should not drop to 0).  
- **Continuous Validation:** After each scrape, check the number of records and key price changes. If a major change is detected (site layout change causing mis-scraping), log an error.

# Maintenance and Updates  
- **Data Updates:** Periodically add new components (e.g. future CPU/GPU launches) into `products` and assign them to classes.  
- **Retailer List:** Monitor new Indian retailers or API changes. Add new adapters if needed. Remove defunct sources.  
- **Dependencies:** Keep libraries (requests, SQLite, etc.) updated. Document configuration.  
- **User Feedback:** Allow the user to manually override or correct mappings (e.g. linking a new product).  
- **Scaling:** If data grows or multiple users join, consider migrating from SQLite to a server DB.  
- **Community Contributions:** Optionally open-source so others can add retailers, improve scrapers, etc.

# MVP Features and Roadmap  
We break development into phases, each with clear deliverables and estimated effort:

| **Phase**   | **Deliverables (MVP Features)**                                               | **Effort** |
|-------------|-------------------------------------------------------------------------------|-----------:|
| **Phase 1** | **Data & Infrastructure:** Scrapers for key retailers/PCPriceTracker; database schema; ingest daily prices. Build solver prototype (basic compatibility & cost minimization). CLI or simple UI to list build cost. | ~80 hrs |
| **Phase 2** | **Analytics & Alerts:** Implement price history metrics (7/30/90d averages, lows, z-scores). Develop alert logic and Telegram/email notifications. Basic equivalence classes and alternative-swapping in solver. | ~60 hrs |
| **Phase 3** | **Dashboard & UI:** Develop web interface (Streamlit/Flask) with Plotly charts (price trends, build timelines). Build management UI (create/edit templates). Polish compatibility rules. | ~60 hrs |
| **Phase 4** | **Refinement:** Comprehensive testing suite; documentation; retention/backup. Tweak heuristics; add optional extensions (e.g. minor peripherals tracking). Prepare for long-term use. | ~40 hrs |

```mermaid
gantt
    title High-Level Roadmap
    dateFormat  YYYY-MM-DD
    section Phase 1 (July 2026)
    Scrapers & DB Init         :done, 2026-07-01, 14d
    Initial Build Solver       :done, 2026-07-15, 10d
    section Phase 2 (Aug 2026)
    Analytics & Buy/Wait Logic :active, 2026-07-25, 20d
    Telegram/Email Alerts      :active, 2026-07-25, 20d
    section Phase 3 (Sep 2026)
    Web Dashboard Frontend     : 2026-08-15, 15d
    Compatibility Refinement   : 2026-08-15, 10d
    section Phase 4 (Oct 2026)
    Testing/Documentation      : 2026-09-01, 15d
    Deployment & Maintenance   : 2026-09-16, 5d
```

**Total Effort Estimate:** ~240 hours. Each phase can be adjusted; initial MVP (Phases 1–2) (~140 hrs) delivers a working advisor. Subsequent phases improve UX and robustness.  

Overall, this design ensures the tool continuously learns from live market data and aids the user in making data-driven PC purchase decisions in the Indian context.

**Sources:** Retailer trust recommendations, PCPriceTracker update frequency, price examples, and PCPartPicker pricing trends concept have informed these design choices.