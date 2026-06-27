# Polymarket Whale Tracker — Overview & Status

**Purpose:** Single-page product overview and current status for building a high-level Go-To-Market (GTM) plan. Use this doc to align product, engineering, and growth.

---

## 1. Product positioning

| Item | Description |
|------|-------------|
| **Product name** | Polymarket Whale Tracker |
| **Tagline** | "Follow the smartest money on Polymarket — across every category" |
| **Value prop** | Whale intelligence, market sentiment, and data tools for Polymarket traders and researchers. Dashboard + Watchlist + Data (Pro) + Whale Tracker + Bots + Backtest. |
| **Reference product** | [Polywhaler](https://www.polywhaler.com/) — layout and feature set are inspired by Polywhaler; branding and copy are our own. |
| **Audience** | Polymarket users who want to follow top traders, see recent whale trades, sentiment, impact analysis, and (Pro) data collection/snapshots. |

---

## 2. Tech stack & architecture

| Layer | Technology | Notes |
|-------|------------|--------|
| **Frontend** | Single HTML file + vanilla JS + CSS | `pm_platform/web/index.html` — no framework; tabs, modals, API calls, localStorage for watchlist. |
| **Backend** | FastAPI | Stateless API; horizontal scaling. |
| **Data** | SQLite (default), Postgres-ready | `DATABASE_URL` for production. |
| **APIs consumed** | Polymarket (CLOB, Gamma, Data), Substack RSS | Via `bots/polyclient` and `pm_platform/api/routers`. |
| **Deployment** | `python run_platform.py` or uvicorn | Serves `/` as the dashboard; `/docs` for OpenAPI. |

**High-level structure:**

```
pm_platform/
├── api/           # FastAPI app + routers (data, whales, news, backtest, jobs, bots)
├── db/            # SQLAlchemy models
├── services/      # Data collector, backtest logic
├── web/           # index.html (full dashboard)
└── data/          # SQLite DB (created on first run)
```

---

## 3. Features implemented (by section)

### 3.1 Navigation & layout

| Feature | Status | Notes |
|---------|--------|--------|
| Main nav tabs | ✅ Done | Dashboard, Watchlist, Data, Whale Tracker, Bots, Backtest. Markets moved under Data. |
| Side padding for ads | ✅ Done | Generous left/right padding (6rem / 8rem) for future ad slots. |
| Full-width content alignment | ✅ Done | News, KPIs, Market Sentiment, Impact row share same horizontal bounds. |
| Polywhaler UI reference | ✅ Done | `.cursor/rules/polywhaler-ui-reference.mdc` — use Polywhaler for layout/feature ideas when extending. |

### 3.2 Dashboard tab

| Feature | Status | Notes |
|---------|--------|--------|
| Latest News & Updates | ✅ Done | Substack RSS + optional @Polymarket tweets. Set `TWITTER_BEARER_TOKEN` (Twitter API v2) for live tweets; else Nitter RSS or placeholder. Ticker + cards. |
| Pro / Upgrade banner | ✅ Done | "Polymarket Whale Tracker Pro unlocks…" + Upgrade button (placeholder link). |
| KPI row | ✅ Done | Total Volume, Buy Orders, Sell Orders, Avg Trade Size — from whale feed; full-width 4-column grid. |
| Market Sentiment box | ✅ Done | Score (-100 to +100), Bearish/Neutral/Bullish tag, gradient bar, insight line, Buy/Sell % bar, Buy/Sell volume. Derived from feed buy/sell ratio. |
| Advanced Impact Analysis | ✅ Done | High / Medium / Low Impact Trades — counts from feed. |
| Recent Whale Trades | ✅ Done | Table: Side, Market, Notional, Whale (link), Impact. Filters (Side, Sort), Refresh. Data from `/api/whales/feed/recent-trades`. |
| Dashboard data source | ✅ Done | Single "Refresh" loads feed + news + updates sentiment + watchlist. |

### 3.3 Watchlist tab

| Feature | Status | Notes |
|---------|--------|--------|
| Watchlist only saved locally (sync card) | ✅ Done | Card with copy + "Sign In to Enable Sync" (button disabled; no auth yet). |
| Suggested Whales to Follow | ✅ Done | Grid of cards from leaderboard (VOL, limit 6). Avatar, username, wallet short, Volume, Markets, "+ Follow" / "In Watchlist". |
| Follow a Whale | ✅ Done | Input (wallet 0x…), "+ Follow" button, hint text. Enter key submits. Adds to watchlist; refreshes suggested + Your Watchlist. |
| Your Watchlist | ✅ Done | Saved Whales + Saved Markets (localStorage). Add from whale/market modals or suggested/Follow. Remove per item. |
| Add/remove from modals | ✅ Done | Whale profile and Market modals have "Add to Watchlist" / "In Watchlist" and Remove. |

### 3.4 Data tab (Pro-gated)

| Feature | Status | Notes |
|---------|--------|--------|
| Pro paywall | ✅ Done | Data tab locked unless `localStorage.pm_pro_subscriber === 'true'`. Paywall card + "Upgrade to Pro"; dev hint for testing. |
| Sub-tabs | ✅ Done | Overview, Collect, Browse Data, Jobs, **Markets** (moved from main nav). |
| Overview | ✅ Done | Stats (Events, Resolutions, Assets, Last Collected), Per-Asset Breakdown, Outcome Distribution chart. |
| Collect | ✅ Done | Market Snapshot, Whale Activity snapshot, 5-min crypto events, Data Collection, Clear Data. |
| Browse Data | ✅ Done | Events / Resolutions browser. |
| Jobs | ✅ Done | Job history table, Refresh. |
| Markets | ✅ Done | Active Markets (limit select, Load Markets), list/tile view, market modal. |

### 3.5 Whale Tracker tab

| Feature | Status | Notes |
|---------|--------|--------|
| Leaderboard | ✅ Done | Category, Period, Sort (PnL/Vol), Show N. List and tile view. Data from `/api/whales/leaderboard`. |
| Whale profile modal | ✅ Done | Avatar, name, wallet, Add to Watchlist. Positions and recent trades loaded via API. |
| Market Intelligence (modal) | ✅ Done | In Market modal: Accumulation, Divergence, Sentiment Shift scores + interpretation text (e.g. “Whales accumulating aggressively”, “High two-sided whale battle”). Data from `/api/intelligence/market/{id}`. |

### 3.6 Bots tab

| Feature | Status | Notes |
|---------|--------|--------|
| Bot cards / actions | ✅ Done | Scanner, Arbitrage, Whale Copy — trigger API endpoints; read-only description. |

### 3.7 Backtest tab

| Feature | Status | Notes |
|---------|--------|--------|
| Run backtest | ✅ Done | Params + Run; uses `/api/backtest/run` and job polling. |

---

## 4. API surface (current)

| Area | Endpoints | Purpose |
|------|-----------|---------|
| **Whales** | `GET /api/whales/leaderboard`, `GET /api/whales/feed/recent-trades`, `GET /api/whales/{wallet}/positions`, `GET /api/whales/{wallet}/trades`, `GET /api/whales/markets/active`, `GET /api/whales/markets/{id}/analysis` | Leaderboard, dashboard feed, whale profile, markets, market analysis. |
| **Intelligence** | `GET /api/intelligence/market/{market_id}?window_hours=24` | Market intelligence: whale accumulation score (0–100), divergence score (0–100), sentiment shift (−100 to +100), supportive stats. |
| **News** | `GET /api/news/feed` | Substack RSS + optional X tweets (set `TWITTER_BEARER_TOKEN` for live @Polymarket tweets); cached 5 min. |
| **Data** | `GET /api/data/stats`, `GET /api/data/events`, `GET /api/data/resolutions`, `POST /api/data/snapshot/markets`, `POST /api/data/snapshot/whales`, `POST /api/data/snapshot/trades`, `POST /api/data/snapshot/prices`, `POST /api/data/collect`, `POST /api/data/collect/sync` | Stats, events, resolutions, snapshots, collection. |
| **Backtest** | `POST /api/backtest/run`, `GET /api/backtest/runs` | Run backtest, list runs. |
| **Jobs** | `GET /api/jobs`, `GET /api/jobs/{id}` | List jobs, job status. |
| **Bots** | `POST /api/bots/scanner`, `POST /api/bots/arbitrage`, `POST /api/bots/whale-copy` | Bot actions. |

---

## 5. UI/UX & design decisions

- **Reference:** Polywhaler for layout and feature ideas (Dashboard → News → Pro CTA → KPIs → Sentiment → Impact → Watchlist → Recent Trades; Watchlist sync + Suggested + Follow a Whale).
- **Theme:** Dark; purple/cyan accents; glass-style cards; consistent section heads and spacing.
- **Responsive:** Side padding and grids adjust; modals and tables usable on smaller screens.
- **Pro / monetization:** Data tab and Upgrade CTA in place; no real auth or billing yet.
- **Ads:** Side margins reserved for future ad slots.

---

## 6. What’s placeholder or not built

| Item | Current state | Needed for GTM |
|------|----------------|----------------|
| **Auth / Sign In** | No auth. "Sign In to Enable Sync" and "Sign In" are disabled/placeholder. | Auth provider (e.g. wallet or email); sync watchlist and Pro status. |
| **Pro subscription** | Unlock via `localStorage.pm_pro_subscriber`. No billing. | Billing (Stripe, etc.), entitlement checks, secure Pro gate. |
| **Watchlist sync** | Local only. | Backend store + auth so watchlist syncs across devices. |
| **Deep Trade / insider detection** | Mentioned in Pro CTA only. | Product definition + backend if offered. |
| **Price & History** | Not in nav. Polywhaler has these. | Decide if needed; add routes + UI if yes. |
| **Events** | No dedicated Events tab. | Optional; align with Polywhaler or drop. |
| **Analytics & experiments** | None. | Events, funnels, A/B tests for GTM. |

---

## 7. Status summary (for GTM planning)

**Shipped and usable today**

- Full dashboard: news, KPIs, sentiment, impact, recent whale trades.
- Watchlist: suggested whales, follow by wallet, saved whales/markets (local).
- Data tab (Pro-gated): overview, collect, browse, jobs, markets — all functional for “Pro” users (localStorage flag).
- Whale Tracker: leaderboard and whale profile modals.
- Bots and Backtest: wired to API.
- Layout and spacing ready for ads; Polywhaler-style structure and Cursor rule for future UI work.

**Depends on product/GTM choices**

- **Monetization:** Turn Pro into real subscriptions (pricing, billing, entitlements).
- **Retention & stickiness:** Auth + watchlist sync so value carries across devices.
- **Differentiation:** Deep Trade / insider-style features if desired; otherwise lean on whale feed, sentiment, and data tools.
- **Distribution:** SEO, content, integrations; product is “tracker + data” narrative.

**Suggested GTM use of this doc**

1. **Positioning:** Use Section 1 and 7 to lock tagline, audience, and key differentiators.
2. **Roadmap:** Use Section 3 (status) and Section 6 (gaps) to order: Auth → Pro billing → Watchlist sync → optional Price/History/Events.
3. **Launch:** Use Section 4 and 5 to describe “what’s live” for early adopters (dashboard + watchlist + Data for Pro testers).
4. **Growth:** Use ad space and Pro CTA to plan first paid and partnership experiments.

---

## 8. Quick reference

| Doc | Purpose |
|-----|---------|
| `pm_platform/README.md` | Setup, run, deploy, API list. |
| `pm_platform/OVERVIEW_AND_STATUS.md` | This file — product overview, status, GTM input. |
| `.cursor/rules/polywhaler-ui-reference.mdc` | UI/feature reference when building new screens. |

---

*Last updated from implementation state; use as living input to your GTM plan.*
