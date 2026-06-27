# WebSockets – Learning Examples

Standalone scripts to explore Polymarket's **real-time WebSocket APIs** —
live order book updates, trade notifications, and crypto price streams.

## Quick Start

```bash
cd websockets

# Use the shared venv from the workspace root
source ../.venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Run any example
python 02_crypto_prices.py --count 20
```

## Two WebSocket Endpoints

Polymarket has **two separate** WebSocket services:

### 1. CLOB WebSocket (Order Book & Trades)

```
wss://ws-subscriptions-clob.polymarket.com/ws/market
```

| Feature | Details |
|---------|---------|
| **Channel** | `MARKET` (public, no auth) |
| **Subscribe with** | `assets_ids` (token IDs) |
| **Messages** | `book`, `price_change`, `last_trade_price`, `tick_size_change` |
| **Custom features** | `best_bid_ask`, `new_market`, `market_resolved` (set `custom_feature_enabled: true`) |

**Subscribe message:**
```json
{
  "type": "MARKET",
  "assets_ids": ["<token_id_1>", "<token_id_2>"]
}
```

**Add more markets after connecting:**
```json
{
  "assets_ids": ["<new_token_id>"],
  "operation": "subscribe"
}
```

### 2. RTDS WebSocket (Crypto Prices & Comments)

```
wss://ws-live-data.polymarket.com
```

| Feature | Details |
|---------|---------|
| **Topics** | `crypto_prices` (Binance), `crypto_prices_chainlink` (Chainlink) |
| **Auth** | None for prices |
| **Keep-alive** | Send PING every 5s |

**Subscribe message:**
```json
{
  "action": "subscribe",
  "subscriptions": [{
    "topic": "crypto_prices",
    "type": "update",
    "filters": "btcusdt,ethusdt,solusdt"
  }]
}
```

## CLOB WebSocket Message Types

### `book` — Full Order Book Snapshot
Sent on first subscribe and whenever a trade affects the book.
```json
{
  "event_type": "book",
  "asset_id": "<token_id>",
  "market": "<condition_id>",
  "bids": [{"price": ".48", "size": "30"}, ...],
  "asks": [{"price": ".52", "size": "25"}, ...],
  "timestamp": "123456789000"
}
```

### `price_change` — Individual Level Update
Sent when an order is placed or cancelled.
```json
{
  "event_type": "price_change",
  "market": "<condition_id>",
  "price_changes": [{
    "asset_id": "<token_id>",
    "price": "0.5",
    "size": "200",
    "side": "BUY",
    "best_bid": "0.5",
    "best_ask": "0.52"
  }]
}
```

### `last_trade_price` — Trade Executed
Sent when a maker and taker order is matched.
```json
{
  "event_type": "last_trade_price",
  "asset_id": "<token_id>",
  "market": "<condition_id>",
  "price": "0.55",
  "size": "100.5",
  "side": "BUY",
  "timestamp": "1750428146322"
}
```

### `tick_size_change` — Tick Size Changed
Sent when price reaches extremes (>0.96 or <0.04).

## RTDS Message Format

```json
{
  "topic": "crypto_prices",
  "type": "update",
  "timestamp": 1753314064237,
  "payload": {
    "symbol": "btcusdt",
    "timestamp": 1753314064213,
    "value": 97234.50
  }
}
```

## Examples

### 01 – Live Order Book
Connect to CLOB WebSocket and stream book snapshots, price changes,
and trades for a single market.

```bash
python 01_live_order_book.py                  # auto-pick a market
python 01_live_order_book.py --token-id <id>
python 01_live_order_book.py --count 20       # stop after 20 messages
```

### 02 – Crypto Prices
Stream live BTC/ETH/SOL prices from the RTDS WebSocket (Binance or Chainlink source).

```bash
python 02_crypto_prices.py                                          # all Binance prices
python 02_crypto_prices.py --symbols btcusdt,ethusdt                # filtered
python 02_crypto_prices.py --source chainlink --symbols btc/usd     # Chainlink
python 02_crypto_prices.py --count 50                               # stop after 50
```

### 03 – Trade Stream
Filter for only trade events on the CLOB WebSocket. Includes whale detection.

```bash
python 03_trade_stream.py                             # auto-pick a market
python 03_trade_stream.py --whale-threshold 500       # alert on big trades
python 03_trade_stream.py --count 30                  # stop after 30 trades
```

### 04 – Multi-Market Monitor
Subscribe to multiple markets on one WebSocket and display a live
dashboard with prices, spreads, and trade counts.

```bash
python 04_multi_market_monitor.py                     # 3 markets
python 04_multi_market_monitor.py --num-markets 5     # 5 markets
python 04_multi_market_monitor.py --count 100         # stop after 100 events
```

## WebSocket vs HTTP Polling

| | HTTP Polling | WebSocket |
|--|-------------|-----------|
| **Latency** | 1-5 seconds (poll interval) | ~10ms (pushed) |
| **Efficiency** | Wastes requests when nothing changes | Only sends when data changes |
| **Complexity** | Simple GET requests | Connection management, reconnect logic |
| **Use case** | Learning, simple scripts | Production bots, real-time dashboards |

## Supported Crypto Symbols

### Binance (`crypto_prices`)
`btcusdt`, `ethusdt`, `solusdt`, `xrpusdt`, ...

### Chainlink (`crypto_prices_chainlink`)
`btc/usd`, `eth/usd`, `sol/usd`, `xrp/usd`, ...
