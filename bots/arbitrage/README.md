# YES/NO Arbitrage Bot

When YES + NO midpoint prices sum to less than $1.00, buy both sides for guaranteed profit at resolution.

## Usage

```bash
# Scan only (no orders)
python -m bots.arbitrage.run --dry-run

# Scan with custom threshold (1.5% edge)
python -m bots.arbitrage.run --dry-run --threshold 0.015

# Live trading (requires env vars)
export POLYMARKET_PRIVATE_KEY=0x...
export POLYMARKET_FUNDER=0x...
python -m bots.arbitrage.run --size 10
```

## Options

| Option | Default | Description |
|--------|---------|-------------|
| `--dry-run` | False | Scan only, do not place orders |
| `--threshold` | 0.01 | Min edge (1 - yes - no), e.g. 0.01 = 1% |
| `--limit` | 20 | Max events to scan |
| `--size` | 10 | Shares per side when live |

## Env vars (live mode)

- `POLYMARKET_PRIVATE_KEY` - Wallet private key
- `POLYMARKET_FUNDER` - Funder/proxy address

## Dependencies

```bash
pip install py-clob-client
```
