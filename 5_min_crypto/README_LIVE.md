# 5-Minute Crypto Live Trading

The bot supports live order placement via the `--live` flag.

## Setup

1. Install dependencies: `pip install -r requirements.txt`
2. Set environment variables:
   - `POLYMARKET_PRIVATE_KEY` - Your wallet private key
   - `POLYMARKET_FUNDER` - Your Polymarket proxy/funder address
   - `POLYMARKET_MAX_SIZE` - (optional) Max shares per order, default 10

## Usage

```bash
# Paper trading (default)
python scripts/run_dry.py live

# Live trading
python scripts/run_dry.py live --live

# Live with max size cap
python scripts/run_dry.py live --live --max-size 5

# Live with kelly strategy
python scripts/run_dry.py live --live --strategy kelly --assets BTC ETH
```

## Safety

- Paper mode is the default; use `--live` only when ready.
- `--max-size` caps each order to reduce risk.
- Resolution and P&L tracking work the same in paper and live modes.
