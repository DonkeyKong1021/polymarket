# PolyMarket

A workspace for exploring [Polymarket](https://polymarket.com) APIs, building trading bots, running a whale-tracking dashboard, and pushing alerts to Discord.

**Main product:** [Polymarket Whale Tracker](pm_platform/) — dashboard, watchlist, whale feed, data collection, backtesting, and bot triggers. Layout inspired by [Polywhaler](https://www.polywhaler.com/).

---

## Quick start

### 1. Python environment

Most of the repo is Python. Use a single venv at the project root:

```bash
cd /path/to/PolyMarket
python3 -m venv .venv
source .venv/bin/activate
pip install -r pm_platform/requirements.txt
pip install -r bots/requirements.txt
```

Individual folders (`gamma_api/`, `clob_api/`, etc.) have their own `requirements.txt` if you only need a subset.

### 2. Run the dashboard

```bash
python run_platform.py
```

Open **http://localhost:8000** for the UI, or **http://localhost:8000/docs** for the API.

### 3. Discord alerts (optional)

| App | Folder | Schedule | What it sends |
|-----|--------|----------|---------------|
| Whale trades | [`vercel-discord/`](vercel-discord/) | Hourly (external cron on Vercel Hobby) | Onsight-style whale trade embeds |
| Daily news | [`vercel-news/`](vercel-news/) | Daily via Vercel cron | Substack RSS digest |

See each folder’s README for deploy steps.

---

## Repository layout

```
PolyMarket/
├── pm_platform/          # Main app — FastAPI backend + web dashboard
├── run_platform.py       # Launcher (avoids stdlib `platform` name clash)
├── bots/                 # Trading & monitoring bots + shared polyclient
├── vercel-discord/       # Hourly whale alerts → Discord (Vercel)
├── vercel-news/          # Daily news alerts → Discord (Vercel)
├── streamlit__ui/        # Earlier Streamlit prototype (superseded by pm_platform)
├── twitter_feed/         # Playwright scraper for @Polymarket posts
├── 5_min_crypto/         # 5-minute crypto market dry-run / live bot
│
├── gamma_api/            # Learning scripts — Gamma (events, markets, search)
├── clob_api/             # Learning scripts — CLOB (order book, midpoints)
├── data_api/             # Learning scripts — trades, prices, leaderboard
├── websockets/           # Learning scripts — live order book, trades, crypto prices
│
├── rtds/                 # Reserved for RTDS examples
└── subgraph/             # Reserved for subgraph examples
```

---

## pm_platform — Whale Tracker

Production-style app: FastAPI API, SQLite (Postgres-ready), single-page dashboard.

| Tab | Purpose |
|-----|---------|
| **Dashboard** | News, KPIs, sentiment, impact analysis, recent whale trades |
| **Watchlist** | Follow whales and markets (localStorage; sync planned) |
| **Data** | Pro-gated collection, snapshots, events, jobs, markets |
| **Whale Tracker** | Leaderboard, profiles, market intelligence |
| **Bots** | Trigger scanner, arbitrage, whale-copy jobs |
| **Backtest** | Run and inspect backtests |

**Docs**

- [pm_platform/README.md](pm_platform/README.md) — setup, API list, deployment
- [pm_platform/OVERVIEW_AND_STATUS.md](pm_platform/OVERVIEW_AND_STATUS.md) — product status and GTM notes

**Stack:** FastAPI · SQLAlchemy · vanilla JS/HTML/CSS · Polymarket CLOB / Gamma / Data APIs

---

## bots/

Shared client library and runnable bots. All bots use `bots/polyclient/` for HTTP wrappers.

| Bot | Command | Description |
|-----|---------|-------------|
| **Market scanner** | `python -m bots.market_scanner.run` | Score markets by arb deviation, spread, OI |
| **Arbitrage** | `python -m bots.arbitrage.run` | Scan YES+NO mispricing |
| **Whale monitor** | `python -m bots.whale_monitor.run` | WebSocket alerts on large trades |
| **Whale copy** | `python -m bots.whale_copy.run` | Snapshot top trader positions |
| **Crypto discrepancy** | `python -m bots.crypto_discrepancy.run` | Compare Polymarket vs external crypto prices |

Each subfolder has its own README.

---

## API learning scripts

Standalone, numbered examples — no auth required for read-only endpoints.

| Folder | API | Examples |
|--------|-----|----------|
| [gamma_api/](gamma_api/) | Gamma | List events, deep dive, markets/tokens, search |
| [clob_api/](clob_api/) | CLOB | Order book, midpoints, live monitor, book analysis |
| [data_api/](data_api/) | Data | Trade history, price history, leaderboard, market deep dive |
| [websockets/](websockets/) | CLOB WS | Live book, crypto prices, trade stream, multi-market |

```bash
source .venv/bin/activate
cd gamma_api && pip install -r requirements.txt && python 01_list_events.py
```

**Base URLs**

| API | URL |
|-----|-----|
| Gamma | `https://gamma-api.polymarket.com` |
| CLOB | `https://clob.polymarket.com` |
| Data | `https://data-api.polymarket.com` |
| CLOB WebSocket | `wss://ws-subscriptions-clob.polymarket.com/ws/market` |

---

## 5_min_crypto/

Paper-trading and live tooling for Polymarket’s 5-minute Up/Down crypto markets.

```bash
cd 5_min_crypto
pip install -r requirements.txt
python scripts/run_dry.py
```

See [5_min_crypto/README.md](5_min_crypto/README.md) and [5_min_crypto/README_LIVE.md](5_min_crypto/README_LIVE.md).

---

## twitter_feed/

Scrapes full posts from [@Polymarket](https://x.com/Polymarket) via Playwright (no paid Twitter API). Results can be saved to the platform news feed:

```bash
pip install playwright httpx
playwright install chromium
python twitter_feed/scrape_playwright.py

# With platform running:
python twitter_feed/scrape_and_save.py
```

See [twitter_feed/README.md](twitter_feed/README.md).

---

## streamlit__ui/

Original Streamlit app (Dashboard, Collect Data, Backtest, Bot Tester). Replaced by `pm_platform/` for production use but still runnable:

```bash
cd streamlit__ui
pip install -r requirements.txt
streamlit run app.py
```

---

## Environment variables

Common variables across apps (set in `.env` at project root or per-app):

| Variable | Used by | Purpose |
|----------|---------|---------|
| `DATABASE_URL` | pm_platform | SQLite default; Postgres in production |
| `TWITTER_BEARER_TOKEN` | pm_platform news | Optional Twitter API v2 (paid) |
| `DISCORD_WEBHOOK_URL` | vercel-discord, vercel-news | Discord channel webhook |
| `CRON_SECRET` | vercel-* | Auth for scheduled / manual cron hits |

Never commit secrets. `.env` and `.env.local` should stay out of git.

---

## Development notes

- Run commands from the **project root** so `bots/` and `pm_platform/` import correctly.
- Use `python run_platform.py` instead of importing `platform` directly (stdlib name conflict).
- UI reference for new dashboard work: `.cursor/rules/polywhaler-ui-reference.mdc`
- Pro features in the Data tab are gated via `localStorage.pm_pro_subscriber` until billing/auth ship.

---

## License

Private / personal project. Polymarket APIs and data are subject to [Polymarket’s terms](https://polymarket.com).
