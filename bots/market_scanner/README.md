# Multi-Market Scanner

Find mispriced or high-opportunity markets across Polymarket categories.

## Usage

```bash
python -m bots.market_scanner.run
python -m bots.market_scanner.run --tag 102892    # 5-min crypto only
python -m bots.market_scanner.run --limit 15 --min-oi 1000
python -m bots.market_scanner.run --sort oi       # Sort by open interest
```

## Options

| Option | Default | Description |
|--------|---------|-------------|
| `--tag` | None | Gamma tag_id (102892 = 5M crypto) |
| `--limit` | 10 | Max events to scan |
| `--min-oi` | 0 | Min open interest ($) |
| `--sort` | arb | Sort by arb, oi, or volume |

## Output

- **YES / NO**: Midpoint prices for each outcome
- **Sum**: YES + NO (should be ~1.0; deviation = arbitrage opportunity)
- **Arb%**: Deviation from $1.00
- **Spd**: Spread
- **OI**: Open interest
