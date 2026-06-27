# Data API – Learning Examples

Standalone scripts to explore Polymarket's **Data API** — the analytics
layer for trades, positions, leaderboards, and market metrics.

## Quick Start

```bash
cd data_api

# Use the shared venv from the workspace root
source ../.venv/bin/activate

# Install the one dependency
pip install -r requirements.txt

# Run any example
python 01_trade_history.py
```

## What is the Data API?

The Data API provides **analytics and historical data** for Polymarket.
All endpoints are public — no authentication needed.

| | Gamma API | CLOB API | Data API |
|--|-----------|----------|----------|
| **Purpose** | Discovery | Trading | Analytics |
| **Base URL** | `gamma-api.polymarket.com` | `clob.polymarket.com` | `data-api.polymarket.com` |
| **Data** | Events, markets | Order books, prices | Trades, positions, PnL |
| **Auth** | None | None for reads | None |

### How the three APIs fit together

```
  Gamma API  →  find a market, get IDs
  CLOB API   →  read/trade the order book, price history
  Data API   →  analyze: who traded, how much, who's winning
```

## Key Endpoints

**Base URL:** `https://data-api.polymarket.com`

### Trades & Activity

| Endpoint | Description |
|----------|-------------|
| `GET /trades` | Trade history for a market or user |
| `GET /activity` | On-chain activity (trades, splits, merges, redeems) |

### Positions & Holdings

| Endpoint | Description |
|----------|-------------|
| `GET /positions` | Current positions for a user |
| `GET /top-holders` | Biggest holders of a market |
| `GET /oi` | Open interest (total $ locked) |

### Leaderboard

| Endpoint | Description |
|----------|-------------|
| `GET /v1/leaderboard` | Top traders by PnL or volume |

### Price History (on CLOB)

| Endpoint | Description |
|----------|-------------|
| `GET /prices-history` | Historical price data (lives on CLOB API) |

## Key IDs You'll Use

- **conditionId** — identifies a market (0x-prefixed hash), used with `/trades`, `/oi`, `/top-holders`
- **eventId** — identifies an event (numeric), used with `/trades`, `/positions`
- **user** — wallet address (0x-prefixed), used with `/positions`, `/trades`, `/activity`
- **token_id** — CLOB token ID (long numeric), used with `/prices-history`

You get all of these from the Gamma API.

## Examples

### 01 – Trade History
Fetch recent trades for a market. See who's buying and selling, at what price, and when.

```bash
python 01_trade_history.py                       # auto-pick a market
python 01_trade_history.py --event-id 16167      # specific event
python 01_trade_history.py --condition-id 0x...   # specific market
```

### 02 – Price History
Fetch historical price data and display it as an ASCII chart. This is the
data that powers the price charts on polymarket.com.

```bash
python 02_price_history.py                       # auto-pick, last 24h
python 02_price_history.py --interval 1w         # last week
python 02_price_history.py --interval max        # all time
python 02_price_history.py --fidelity 5          # 5-minute candles
```

### 03 – Leaderboard
View top traders ranked by profit or volume, filtered by category and time period.

```bash
python 03_leaderboard.py                               # overall, today, by PnL
python 03_leaderboard.py --category CRYPTO --period WEEK
python 03_leaderboard.py --order-by VOL --period ALL
```

### 04 – Market Deep Dive
Combine multiple endpoints to build a full picture of a single market:
trades, open interest, top holders, and a whale spotlight.

```bash
python 04_market_deep_dive.py                    # auto-pick a market
python 04_market_deep_dive.py --event-id 16167   # specific event
```

## Useful Patterns

### "Find a market, then analyze it"

```python
# 1. Find market via Gamma
event = httpx.get("https://gamma-api.polymarket.com/events/slug/my-event").json()
condition_id = event["markets"][0]["conditionId"]

# 2. Get trades from Data API
trades = httpx.get(f"https://data-api.polymarket.com/trades?market={condition_id}").json()

# 3. Get price history from CLOB
token_id = json.loads(event["markets"][0]["clobTokenIds"])[0]
history = httpx.get(f"https://clob.polymarket.com/prices-history?market={token_id}&interval=1w").json()
```

### "Find a whale, then see their portfolio"

```python
# 1. Get leaderboard
leaders = httpx.get("https://data-api.polymarket.com/v1/leaderboard?orderBy=PNL&timePeriod=WEEK").json()
whale = leaders[0]["proxyWallet"]

# 2. See their positions
positions = httpx.get(f"https://data-api.polymarket.com/positions?user={whale}").json()

# 3. See their trades
trades = httpx.get(f"https://data-api.polymarket.com/trades?user={whale}").json()
```
