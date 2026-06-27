# Whale Activity Monitor

Alert when large trades occur on Polymarket markets.

## Usage

```bash
# From project root, with venv activated
source ../.venv/bin/activate

# Default: monitor 3 markets, alert on trades >= $500 notional
python -m bots.whale_monitor.run

# Custom threshold
python -m bots.whale_monitor.run --threshold 1000

# More markets, stop after 50 trades
python -m bots.whale_monitor.run --num-markets 5 --count 50
```

## Options

| Option | Default | Description |
|--------|---------|-------------|
| `--threshold` | 500 | Alert when trade notional (price × size) >= this ($) |
| `--num-markets` | 3 | Number of markets to monitor |
| `--count` | 0 | Stop after N trades (0 = infinite) |

## Integration

To send alerts to Discord or Slack, edit the `_alert()` function in `run.py` and add your webhook.
