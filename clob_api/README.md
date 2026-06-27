# CLOB API – Learning Examples

Standalone scripts to explore Polymarket's **CLOB (Central Limit Order Book)** —
the trading API where orders are placed and filled.

## Quick Start

```bash
cd clob_api

# Use the shared venv from the workspace root
source ../.venv/bin/activate

# Install the one dependency
pip install -r requirements.txt

# Run any example
python 01_order_book.py
```

## What is the CLOB?

The CLOB is Polymarket's hybrid-decentralized order book. It handles:
- **Off-chain**: order matching and ordering (fast)
- **On-chain**: settlement via signed EIP-712 order messages (secure, non-custodial)

### CLOB vs Gamma

| | Gamma API | CLOB API |
|--|-----------|----------|
| **Purpose** | Discovery (find markets) | Trading (place orders, read books) |
| **Auth** | None needed | None for reads; API key + wallet for writes |
| **Base URL** | `gamma-api.polymarket.com` | `clob.polymarket.com` |
| **Data** | Events, metadata, slugs | Order books, prices, orders |

### Typical workflow

```
1. Gamma API  →  find a market, get token IDs
2. CLOB API   →  read the order book for those tokens
3. CLOB API   →  place orders (auth required)
```

## Public Endpoints (no auth needed)

These are the read-only endpoints used in these examples:

| Endpoint | Description |
|----------|-------------|
| `GET /book?token_id=...` | Full order book (bids + asks) |
| `GET /midpoint?token_id=...` | Midpoint price (avg of best bid & ask) |
| `GET /price?token_id=...&side=BUY` | Effective BUY execution price |
| `GET /price?token_id=...&side=SELL` | Effective SELL execution price |

### Auth-required endpoints (for reference)

| Endpoint | Description |
|----------|-------------|
| `POST /order` | Place an order |
| `DELETE /order` | Cancel an order |

### WebSocket (real-time streaming)

```
wss://ws-subscriptions-clob.polymarket.com/ws/
Channel: "market" — public, no auth
```

## Understanding the Order Book

```
        ASKS (sellers)         ← you BUY from these
  $0.62  ████████  120 shares
  $0.61  ████       60 shares
  $0.60  ██████     90 shares  ← best ask (lowest)
      ─── spread: $0.02 ───
  $0.58  ████████  100 shares  ← best bid (highest)
  $0.57  ██████     85 shares
  $0.56  ████       50 shares
        BIDS (buyers)          ← you SELL to these
```

- **Best bid**: highest price someone is willing to pay
- **Best ask**: lowest price someone is willing to sell
- **Spread**: gap between best bid and best ask
- **Midpoint**: (best_bid + best_ask) / 2
- **Depth**: total shares available at a price level

## Examples

### 01 – Order Book
Fetch a live order book and display it as a visual depth table with bids, asks, and spread.

```bash
python 01_order_book.py                     # auto-picks a live market
python 01_order_book.py --token-id <id>     # specific token
```

### 02 – Midpoint & Price
Hit all three price endpoints (`/midpoint`, `/price?side=BUY`, `/price?side=SELL`)
for both YES and NO tokens. Shows how YES + NO ≈ $1.00.

```bash
python 02_midpoint_and_price.py
python 02_midpoint_and_price.py --yes-token <id> --no-token <id>
```

### 03 – Live Book Monitor
Poll the order book every N seconds and display a streaming table of
midpoint, spread, depth, and price changes.

```bash
python 03_live_book_monitor.py                  # 5s interval, auto-pick
python 03_live_book_monitor.py --interval 2     # every 2 seconds
python 03_live_book_monitor.py --count 20       # stop after 20 snapshots
```

### 04 – Book Analysis
Compute real trading metrics from the book: cumulative depth, liquidity,
bid/ask imbalance, VWAP, and slippage.

```bash
python 04_book_analysis.py                     # auto-picks a live market
python 04_book_analysis.py --token-id <id>     # specific token
```

## Key Concepts

### Token IDs
Every market has two tokens: **YES** and **NO**. You get token IDs from the
Gamma API's `clobTokenIds` field. These are the long numeric strings you
pass to CLOB endpoints.

### Prices: $0 to $1
Each token trades between $0.00 and $1.00. If you buy YES at $0.60 and the
outcome is YES, you get $1.00 (profit: $0.40). If the outcome is NO, you
lose your $0.60.

### YES + NO ≈ $1.00
Since exactly one outcome wins and pays $1, the YES and NO prices should
always sum to approximately $1. If they don't, there's an arbitrage
opportunity.

### Fees
Currently 0 bps for both makers and takers (subject to change).
