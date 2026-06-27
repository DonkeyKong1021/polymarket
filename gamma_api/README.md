# Gamma API – Learning Examples

Standalone scripts to explore Polymarket's **Gamma API** — the public, read-only
discovery layer that powers market search on polymarket.com.

## Quick Start

```bash
cd gamma_api

# Use the shared venv from the workspace root
source ../.venv/bin/activate

# Install the one dependency
pip install -r requirements.txt

# Run any example
python 01_list_events.py
```

## What is the Gamma API?

Gamma is Polymarket's **public REST API** for discovering events and markets.
It does **not** require authentication.

| Concept | Description |
|---------|-------------|
| **Event** | A real-world question (e.g. "Will BTC go up in the next 5 min?") |
| **Market** | A tradeable binary outcome within an event |
| **Token** | A YES or NO share you buy/sell on the CLOB order book |

**Base URL:** `https://gamma-api.polymarket.com`

### Key Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/events` | GET | List/search events (supports filters) |
| `/events/:id` | GET | Single event by numeric ID |
| `/events/slug/:slug` | GET | Single event by URL slug |
| `/markets` | GET | List markets directly |
| `/markets/:id` | GET | Single market by ID |

### Data Flow

```
Gamma API (discovery, read-only)
  └── Event
       └── Market
            ├── clobTokenIds[0] → YES token
            └── clobTokenIds[1] → NO token

CLOB API (trading, requires auth)
  └── Uses token IDs from Gamma to place orders
```

## Examples

### 01 – List Events
The simplest call: fetch recent events and print their titles, dates, and IDs.

```bash
python 01_list_events.py
```

### 02 – Event Deep Dive
Fetch a single event and inspect every field — markets, tokens, prices, tags.

```bash
python 02_event_deep_dive.py                  # latest event
python 02_event_deep_dive.py --id 123456      # by ID
python 02_event_deep_dive.py --slug "my-slug" # by slug
```

### 03 – Markets & Tokens
Explore the `/markets` endpoint and understand how tokens relate to events.

```bash
python 03_markets_and_tokens.py
python 03_markets_and_tokens.py --market-id 12345
```

### 04 – Search & Filter
Use query params to filter events by tag, status, and more.

```bash
python 04_search_and_filter.py                # recent events
python 04_search_and_filter.py --tag 102892   # 5-min crypto events only
python 04_search_and_filter.py --closed        # settled/closed events
python 04_search_and_filter.py --active        # only active events
```

## Useful Reference

### 5-Minute Crypto Events

| Asset | Series Slug | Tag ID |
|-------|------------|--------|
| BTC | `btc-up-or-down-5m` | 102892 |
| ETH | `eth-up-or-down-5m` | 102892 |
| XRP | `xrp-up-or-down-5m` | 102892 |

### Gamma vs CLOB

- **Gamma API** = read-only discovery (no auth needed)
- **CLOB API** = trading (requires API key + wallet signature)

You use Gamma to *find* markets and get token IDs, then use the CLOB to *trade* them.
