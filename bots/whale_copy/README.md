# Whale Copy-Trading Bot

Mirror positions of top PnL traders from the Polymarket leaderboard.

## Usage

```bash
# Dry run - show what would be copied
python -m bots.whale_copy.run --dry-run

# Copy top 5 whales at 10% scale
python -m bots.whale_copy.run --dry-run --top 5 --scale 0.1

# Live trading
export POLYMARKET_PRIVATE_KEY=0x...
export POLYMARKET_FUNDER=0x...
python -m bots.whale_copy.run
```

## Options

| Option | Default | Description |
|--------|---------|-------------|
| `--dry-run` | False | Show positions, do not place orders |
| `--top` | 3 | Number of top whales to copy |
| `--scale` | 0.1 | Scale position size (0.1 = 10% of whale size) |
| `--max-per-order` | 50 | Max shares per order |
| `--min-position` | 10 | Min whale position size to consider |

## How it works

1. Fetches leaderboard (orderBy=PNL, timePeriod=WEEK)
2. For top N whales, fetches their positions via Data API
3. Filters by minimum position size
4. Places buy orders at midpoint, scaled to your bankroll

## Delay

The bot does not add artificial delay. For production, consider adding a confirmation delay to avoid front-running (e.g. wait 30-60s after whale trade before copying).
