# Polymarket Bots – Test UI

Streamlit app to collect backtest data, run backtests, and test bots.

## Quick Start

```bash
cd /path/to/PolyMarket
source .venv/bin/activate
pip install -r ui/requirements.txt

# Run from project root so imports work
cd ui && streamlit run app.py
```

Or from project root:

```bash
streamlit run ui/app.py
```

## Pages

| Page | Description |
|------|-------------|
| **Dashboard** | Overview of stored backtest data |
| **Collect Data** | Fetch closed 5-min events from Gamma, resolve with Binance prices |
| **Backtest** | Run strategies (mid, undervalued, kelly) on stored data |
| **Bot Tester** | Run Market Scanner, Arbitrage Scanner, Whale Copy (dry-run) |

## Data Storage

- `ui/data/backtest_events.json` – Closed events with token IDs
- `ui/data/backtest_resolutions.json` – Resolved outcomes (Up/Down) and prices

## Dependencies

- streamlit
- httpx (from bots)
- pandas
