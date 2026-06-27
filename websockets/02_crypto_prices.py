"""
Example 2 – Real-Time Crypto Prices (RTDS)
============================================
Stream live cryptocurrency prices from Polymarket's Real-Time Data
Socket (RTDS).  This is a DIFFERENT WebSocket from the CLOB — it
streams reference prices, not order book data.

RTDS WebSocket URL:
  wss://ws-live-data.polymarket.com

Two price sources available:
  1. Binance  (topic: "crypto_prices")
     Symbols: btcusdt, ethusdt, solusdt, xrpusdt, ...
  2. Chainlink (topic: "crypto_prices_chainlink")
     Symbols: btc/usd, eth/usd, sol/usd, xrp/usd, ...

No auth needed for either source.

Subscribe message format:
  {
    "action": "subscribe",
    "subscriptions": [{
      "topic": "crypto_prices",
      "type": "update",
      "filters": "btcusdt,ethusdt"    ← optional, comma-separated
    }]
  }

Run:
    python 02_crypto_prices.py
    python 02_crypto_prices.py --source binance --symbols btcusdt,ethusdt,solusdt
    python 02_crypto_prices.py --source chainlink --symbols btc/usd,eth/usd
    python 02_crypto_prices.py --count 50

Ctrl+C to stop.
"""

import argparse
import asyncio
import json
from datetime import datetime, timezone

import websockets

RTDS_WS = "wss://ws-live-data.polymarket.com"


async def stream_prices(
    source: str = "binance",
    symbols: str = "",
    max_count: int = 0,
):
    """Connect to RTDS and stream crypto prices."""
    if source == "chainlink":
        topic = "crypto_prices_chainlink"
        msg_type = "*"
        filters = json.dumps({"symbol": symbols}) if symbols and "," not in symbols else symbols
    else:
        topic = "crypto_prices"
        msg_type = "update"
        filters = symbols  # comma-separated: "btcusdt,ethusdt"

    subscribe_msg = json.dumps({
        "action": "subscribe",
        "subscriptions": [{
            "topic": topic,
            "type": msg_type,
            **({"filters": filters} if filters else {}),
        }],
    })

    print("=" * 70)
    print(f"Live Crypto Prices — Source: {source.upper()}")
    print(f"Topic: {topic}")
    if symbols:
        print(f"Symbols: {symbols}")
    else:
        print("Symbols: ALL (no filter)")
    print(f"Connecting to {RTDS_WS}")
    print("=" * 70)

    # Track latest prices for summary
    latest: dict[str, dict] = {}
    count = 0

    print(f"\n  {'#':>5}  {'Time':>12}  {'Symbol':<12}  {'Price':>14}  {'Δ':>10}")
    print(f"  {'─' * 5}  {'─' * 12}  {'─' * 12}  {'─' * 14}  {'─' * 10}")

    try:
        async with websockets.connect(RTDS_WS) as ws:
            await ws.send(subscribe_msg)

            # Keep connection alive with periodic pings
            async def ping_loop():
                while True:
                    try:
                        await asyncio.sleep(5)
                        await ws.ping()
                    except Exception:
                        break

            ping_task = asyncio.create_task(ping_loop())

            try:
                async for raw_msg in ws:
                    # Skip non-JSON messages (pings, acks, empty frames)
                    if not raw_msg or not raw_msg.strip():
                        continue
                    try:
                        data = json.loads(raw_msg)
                    except json.JSONDecodeError:
                        continue

                    payload = data.get("payload") or {}
                    symbol = payload.get("symbol", "?")
                    value = payload.get("value")
                    ts = payload.get("timestamp")

                    if value is None:
                        continue

                    count += 1
                    time_str = ""
                    if ts:
                        dt = datetime.fromtimestamp(ts / 1000, tz=timezone.utc)
                        time_str = dt.strftime("%H:%M:%S.%f")[:12]

                    # Compute delta from previous price
                    prev = latest.get(symbol, {}).get("value")
                    delta_str = ""
                    if prev is not None:
                        delta = value - prev
                        delta_str = f"{'+'if delta >= 0 else ''}{delta:.2f}"

                    latest[symbol] = {"value": value, "ts": ts}

                    print(f"  {count:>5}  {time_str:>12}  {symbol:<12}  ${value:>13,.2f}  {delta_str:>10}")

                    if max_count > 0 and count >= max_count:
                        print(f"\n  Reached {max_count} messages, stopping.")
                        break

            finally:
                ping_task.cancel()

    except websockets.exceptions.ConnectionClosed as e:
        print(f"\n  Connection closed: {e}")
    except KeyboardInterrupt:
        print(f"\n  Stopped after {count} messages.")

    # Summary
    if latest:
        print(f"\n{'─' * 70}")
        print("  Latest prices seen:")
        for sym in sorted(latest):
            print(f"    {sym:<14}  ${latest[sym]['value']:>13,.2f}")

    print(f"""
{'=' * 70}
TWO WEBSOCKET ENDPOINTS:
{'=' * 70}
  1. CLOB WebSocket (order book updates):
     wss://ws-subscriptions-clob.polymarket.com/ws/
     → Book snapshots, price changes, trades

  2. RTDS WebSocket (reference data):
     wss://ws-live-data.polymarket.com
     → Crypto prices, comments

  The CLOB WS tracks Polymarket order books.
  The RTDS WS tracks external reference prices (Binance/Chainlink).

  For 5-min crypto trading, you might use BOTH:
    • RTDS for live BTC/ETH price → predict up or down
    • CLOB WS for order book updates → time your entry
""")


def main():
    parser = argparse.ArgumentParser(description="Stream live crypto prices from RTDS")
    parser.add_argument("--source", choices=["binance", "chainlink"], default="binance",
                        help="Price source (default: binance)")
    parser.add_argument("--symbols", type=str, default="",
                        help="Comma-separated symbols to filter (e.g. btcusdt,ethusdt)")
    parser.add_argument("--count", type=int, default=0, help="Stop after N messages (0 = infinite)")
    args = parser.parse_args()

    asyncio.run(stream_prices(source=args.source, symbols=args.symbols, max_count=args.count))


if __name__ == "__main__":
    main()
