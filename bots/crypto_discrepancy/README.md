# Crypto Price vs Market Discrepancy Bot

Alert when 5-min market implied probability diverges from "true" probability estimated from live crypto price vs window-start price.

## Usage

```bash
python -m bots.crypto_discrepancy.run
python -m bots.crypto_discrepancy.run --threshold 0.15
python -m bots.crypto_discrepancy.run --asset ETH --count 20
```

## Options

| Option | Default | Description |
|--------|---------|-------------|
| `--asset` | BTC | Asset (BTC, ETH, XRP, SOL) |
| `--threshold` | 0.1 | Alert when \|implied - true\| >= this |
| `--count` | 0 | Stop after N checks (0 = infinite) |

## How it works

- Subscribes to RTDS WebSocket for live crypto price
- Polls Gamma for active 5-min events
- Fetches YES midpoint from CLOB (implied P(Up))
- Fetches price at window start via Binance (historical)
- Estimates "true" P(Up) from (current - start) / start
- Alerts when divergence exceeds threshold
