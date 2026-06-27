# PolyMarket 5-Minute Crypto Prediction Dry Run Bot

A **dry-run (paper trading)** bot for PolyMarket's 5-minute Up/Down markets. It discovers markets, simulates orders using live orderbook data, and tracks hypothetical P&L by resolving outcomes with a price feed. **No real orders are placed** and no wallet or CLOB API keys are required.

## Features

- **Multi-asset:** BTC, ETH, and XRP 5-minute Up/Down markets.
- **4 strategies:** `mid` (follow the crowd), `best_ask` (always buy Up), `undervalued` (contrarian edge), `kelly` (Kelly-sized bets).
- **3 modes:** `live` (poll and simulate in real time), `backtest` (replay closed events), `report` (stats and CSV export).
- **Persistent ledger:** Orders and resolutions are saved to a JSON file, surviving restarts.
- **Smart discovery:** Only simulates orders for events whose 5-minute window hasn't started yet.
- **Reporting:** Win rate, total/avg/best/worst P&L, daily breakdown, per-asset stats, CSV export.

## Requirements

- Python 3.10+
- `httpx`, `python-dotenv` (see `requirements.txt`)

## Setup

```bash
cd /path/to/PolyMarket
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Configuration (optional)

Environment variables (or a `.env` file in the project root):

| Variable | Default | Description |
|----------|---------|-------------|
| `GAMMA_BASE_URL` | `https://gamma-api.polymarket.com` | Gamma API base URL |
| `CLOB_BASE_URL` | `https://clob.polymarket.com` | CLOB API base URL |
| `PRICE_SOURCE` | `coingecko` | Price feed: `coingecko`, `binance`, or `chainlink` |
| `CHAINLINK_API_KEY` | (empty) | Required only if `PRICE_SOURCE=chainlink` |

**Resolution note:** PolyMarket resolves using [Chainlink BTC/USD](https://data.chain.link/streams/btc-usd). This bot uses CoinGecko or Binance by default for dry-run resolution. P&L may differ slightly from real resolution.

## Usage

### Live mode (default)

Poll for new events, simulate orders, resolve when windows end. Press Ctrl+C to stop.

```bash
# BTC only, mid strategy (default)
python scripts/run_dry.py live

# BTC + ETH, kelly strategy
python scripts/run_dry.py live --assets BTC ETH --strategy kelly

# All three assets, undervalued strategy
python scripts/run_dry.py live --assets BTC ETH XRP --strategy undervalued
```

### Backtest mode

Replay closed events with historical prices.

```bash
# Backtest BTC with mid strategy
python scripts/run_dry.py backtest

# Backtest all assets with kelly, export CSV
python scripts/run_dry.py backtest --assets BTC ETH XRP --strategy kelly --csv results.csv
```

### Report mode

Print stats from an existing ledger file.

```bash
python scripts/run_dry.py report
python scripts/run_dry.py report --csv export.csv
```

### Common flags

| Flag | Description |
|------|-------------|
| `--ledger PATH` | Ledger JSON file (default: `data/ledger.json`) |
| `--assets BTC ETH XRP` | Assets to trade (live/backtest) |
| `--strategy NAME` | Strategy: `mid`, `best_ask`, `undervalued`, `kelly` |
| `--csv PATH` | Export resolved events to CSV (backtest/report) |
| `--limit N` | Max events to fetch in backtest (default: 100) |

## Strategies

| Name | Description |
|------|-------------|
| `mid` | Buy 1 share of the outcome with the higher midpoint (follow the crowd). |
| `best_ask` | Buy 1 share of Up at best ask (simple baseline). |
| `undervalued` | Buy the outcome whose mid is below 0.48 (contrarian edge). |
| `kelly` | Kelly-criterion sizing: bet size proportional to edge, capped at quarter-Kelly. |

## Project layout

```
config.py                   Configuration from environment
src/
  models.py                 FiveMinEvent, PaperOrder data models
  gamma_client.py           Gamma API: discover events (BTC/ETH/XRP, open/closed)
  clob_client.py            CLOB API: orderbook and midpoint (read-only)
  strategy.py               Strategy protocol + 4 implementations
  ledger.py                 Paper ledger: orders, resolution, P&L, persistence, CSV export
  price_feed.py             Price feed: CoinGecko, Binance, Chainlink (stub)
  resolver.py               Resolve Up/Down from price at window start/end
  backtest.py               Backtest mode: replay closed events
scripts/
  run_dry.py                CLI entry point: live / backtest / report
data/
  ledger.json               Auto-created persistent ledger
requirements.txt
.env.example
```

## Example output

```
2026-02-14 14:02:17 [INFO] Live dry-run: assets=['BTC'] strategy=mid ledger=data/ledger.json
2026-02-14 14:02:17 [INFO] Fetched 46 events for BTC (closed=False)
2026-02-14 14:02:18 [INFO] Paper order: btc-updown-5m-1771095600 [BTC] Up @ 0.5250 x 1.0
2026-02-14 14:07:18 [INFO] Resolved btc-updown-5m-1771095600 [BTC]: Up (BTC 97321.00 -> 97345.00) P&L=0.48
2026-02-14 14:07:18 [INFO] P&L=0.48 | events=1 wins=1 wr=100%
```
