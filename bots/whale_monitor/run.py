#!/usr/bin/env python3
"""
Whale Activity Monitor
======================
Alert when large trades occur on Polymarket. Subscribes to CLOB WebSocket
and emits alerts when trade notional (size * price) exceeds a threshold.

APIs: CLOB WebSocket (last_trade_price), optionally Data API (trades).

Run:
    python -m bots.whale_monitor.run
    python -m bots.whale_monitor.run --threshold 500
    python -m bots.whale_monitor.run --num-markets 5 --count 50
"""

import argparse
import asyncio
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

# Add project root for imports
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import websockets

CLOB_WS = "wss://ws-subscriptions-clob.polymarket.com/ws/market"


def _fetch_markets(num: int = 3):
    from bots.polyclient.gamma import fetch_live_markets
    return fetch_live_markets(num=num)


def _alert(message: str, notional: float, threshold: float, trade: dict):
    """Emit whale alert. Override for Discord/Slack integration."""
    ts = trade.get("timestamp", "")
    time_str = ""
    if ts:
        try:
            dt = datetime.fromtimestamp(int(ts) / 1000, tz=timezone.utc)
            time_str = dt.strftime("%H:%M:%S")
        except (ValueError, TypeError):
            time_str = "?"
    side = trade.get("side", "?")
    price = trade.get("price", "?")
    size = trade.get("size", "?")
    print(f"\n  *** WHALE ALERT *** {message}")
    print(f"  Side: {side} | Price: ${price} | Size: {size} | Notional: ${notional:,.2f} (>{threshold})")
    print(f"  Time: {time_str}\n")


async def monitor(
    token_ids: list[str],
    labels: dict[str, str],
    threshold: float = 500.0,
    max_count: int = 0,
):
    """Connect to CLOB WebSocket and alert on whale trades."""
    subscribe_msg = json.dumps({
        "type": "MARKET",
        "assets_ids": token_ids,
    })

    print("=" * 70)
    print("Whale Activity Monitor")
    print(f"Markets: {len(token_ids)} | Threshold: ${threshold:,.2f} notional")
    print("=" * 70)
    print("\n  Waiting for trades (Ctrl+C to stop)...\n")

    trade_count = 0
    whale_count = 0

    try:
        async with websockets.connect(CLOB_WS) as ws:
            await ws.send(subscribe_msg)

            async for raw_msg in ws:
                if not raw_msg or not raw_msg.strip():
                    continue
                try:
                    parsed = json.loads(raw_msg)
                except json.JSONDecodeError:
                    continue

                messages = parsed if isinstance(parsed, list) else [parsed]
                for data in messages:
                    if not isinstance(data, dict):
                        continue
                    if data.get("event_type") != "last_trade_price":
                        continue

                    trade_count += 1
                    price = float(data.get("price", 0))
                    size = float(data.get("size", 0))
                    notional = price * size

                    if threshold > 0 and notional >= threshold:
                        whale_count += 1
                        asset_id = data.get("asset_id", "")
                        label = labels.get(asset_id, asset_id[:20] + "...")
                        _alert(
                            f"Large trade on: {label}",
                            notional, threshold, data,
                        )

                    if max_count > 0 and trade_count >= max_count:
                        print(f"\n  Reached {max_count} trades, stopping.")
                        return

    except websockets.exceptions.ConnectionClosed as e:
        print(f"\n  Connection closed: {e}")
    except KeyboardInterrupt:
        pass

    print(f"\n  Summary: {trade_count} trades, {whale_count} whale alerts")


def main():
    parser = argparse.ArgumentParser(description="Whale Activity Monitor")
    parser.add_argument("--threshold", type=float, default=500.0,
                        help="Alert when trade notional >= this ($)")
    parser.add_argument("--num-markets", type=int, default=3,
                        help="Number of markets to monitor")
    parser.add_argument("--count", type=int, default=0,
                        help="Stop after N trades (0 = infinite)")
    args = parser.parse_args()

    markets = _fetch_markets(args.num_markets)
    if not markets:
        print("No active markets found.")
        sys.exit(1)

    token_ids = [t for t, _ in markets]
    labels = {tid: label for tid, label in markets}

    print(f"Monitoring {len(markets)} markets:")
    for i, (tid, label) in enumerate(markets, 1):
        print(f"  {i}. {label}")
    print()

    asyncio.run(monitor(token_ids, labels,
                        threshold=args.threshold,
                        max_count=args.count))


if __name__ == "__main__":
    main()
