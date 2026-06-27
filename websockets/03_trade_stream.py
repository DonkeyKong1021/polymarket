"""
Example 3 – Live Trade Stream
===============================
Subscribe to the CLOB market channel and specifically capture trade
events (last_trade_price messages).  Every time a maker and taker
order is matched, you get a real-time notification.

This is useful for:
  • Watching trades happen in real-time
  • Building a trade tape / ticker
  • Detecting large trades ("whale alerts")
  • Computing real-time volume

Message type: "last_trade_price"
  {
    "event_type": "last_trade_price",
    "asset_id": "<token_id>",
    "market": "<condition_id>",
    "price": "0.55",
    "size": "100.5",
    "side": "BUY",
    "fee_rate_bps": "0",
    "timestamp": "1750428146322"
  }

Run:
    python 03_trade_stream.py
    python 03_trade_stream.py --token-id <id>
    python 03_trade_stream.py --whale-threshold 500  # alert on trades > 500 shares

Ctrl+C to stop.
"""

import argparse
import asyncio
import json
from datetime import datetime, timezone

import httpx
import websockets

CLOB_WS = "wss://ws-subscriptions-clob.polymarket.com/ws/market"
GAMMA_URL = "https://gamma-api.polymarket.com"
CLOB_URL = "https://clob.polymarket.com"


def fetch_live_tokens() -> tuple[list[str], str]:
    """Auto-fetch YES and NO tokens from a live market.

    Returns ([yes_token, no_token], description).
    """
    with httpx.Client(timeout=30.0) as client:
        resp = client.get(f"{GAMMA_URL}/events", params={
            "active": "true", "closed": "false", "limit": 20,
        })
        resp.raise_for_status()
        events = resp.json()

        for ev in events:
            for m in ev.get("markets") or []:
                if not m.get("enableOrderBook"):
                    continue
                raw = m.get("clobTokenIds", "[]")
                tokens = json.loads(raw) if isinstance(raw, str) else raw
                if len(tokens) != 2:
                    continue
                try:
                    check = client.get(f"{CLOB_URL}/book", params={"token_id": tokens[0]})
                    if check.status_code == 200:
                        label = m.get("question", ev.get("title", "?"))
                        return tokens, label
                except Exception:
                    continue

    raise SystemExit("No active market with a live CLOB order book found!")


async def stream_trades(
    token_ids: list[str],
    label: str,
    whale_threshold: float = 0,
    max_count: int = 0,
):
    """Connect to CLOB WS and stream trade events."""
    subscribe_msg = json.dumps({
        "type": "MARKET",
        "assets_ids": token_ids,
    })

    print("=" * 70)
    print(f"Live Trade Stream: {label}")
    print(f"Tokens: {len(token_ids)} subscribed")
    if whale_threshold > 0:
        print(f"Whale alert threshold: > {whale_threshold} shares")
    print(f"Connecting to {CLOB_WS}")
    print("=" * 70)

    # Stats
    trade_count = 0
    total_volume = 0.0
    total_notional = 0.0
    buy_count = 0
    sell_count = 0
    msg_count = 0

    print(f"\n  Waiting for trades (other message types are filtered out)...\n")
    print(f"  {'#':>5}  {'Time':>12}  {'Side':>4}  {'Price':>8}  {'Size':>10}  {'Notional':>10}  {'Alert'}")
    print(f"  {'─' * 5}  {'─' * 12}  {'─' * 4}  {'─' * 8}  {'─' * 10}  {'─' * 10}  {'─' * 8}")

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
                stop = False
                for data in messages:
                    if not isinstance(data, dict):
                        continue
                    event_type = data.get("event_type", "")
                    msg_count += 1

                    # Only process trade events
                    if event_type != "last_trade_price":
                        continue

                    trade_count += 1
                    price = float(data.get("price", 0))
                    size = float(data.get("size", 0))
                    side = data.get("side", "?")
                    ts = data.get("timestamp")
                    notional = price * size

                    total_volume += size
                    total_notional += notional
                    if side == "BUY":
                        buy_count += 1
                    else:
                        sell_count += 1

                    time_str = ""
                    if ts:
                        dt = datetime.fromtimestamp(int(ts) / 1000, tz=timezone.utc)
                        time_str = dt.strftime("%H:%M:%S.%f")[:12]

                    # Whale detection
                    alert = ""
                    if whale_threshold > 0 and size >= whale_threshold:
                        alert = "🐋 WHALE"

                    print(f"  {trade_count:>5}  {time_str:>12}  {side:>4}  ${price:>7.3f}  "
                          f"{size:>10.2f}  ${notional:>9.2f}  {alert}")

                    if max_count > 0 and trade_count >= max_count:
                        print(f"\n  Reached {max_count} trades, stopping.")
                        stop = True
                        break
                if stop:
                    break

    except websockets.exceptions.ConnectionClosed as e:
        print(f"\n  Connection closed: {e}")
    except KeyboardInterrupt:
        pass

    # Summary
    print(f"""
{'─' * 70}
  Trade Stream Summary:
    Total messages received: {msg_count}
    Trades captured:         {trade_count}
    Buy trades:              {buy_count}
    Sell trades:             {sell_count}
    Total volume:            {total_volume:,.2f} shares
    Total notional:          ${total_notional:,.2f}
    Avg trade size:          {total_volume / trade_count if trade_count else 0:,.2f} shares
""")


def main():
    parser = argparse.ArgumentParser(description="Stream live trades from CLOB WebSocket")
    parser.add_argument("--token-id", type=str, help="Token ID (subscribes to just this one)")
    parser.add_argument("--whale-threshold", type=float, default=0,
                        help="Alert on trades larger than this (shares)")
    parser.add_argument("--count", type=int, default=0, help="Stop after N trades (0 = infinite)")
    args = parser.parse_args()

    if args.token_id:
        token_ids = [args.token_id]
        label = "(user-provided token)"
    else:
        print("No --token-id given, auto-fetching from Gamma...\n")
        token_ids, label = fetch_live_tokens()

    asyncio.run(stream_trades(token_ids, label,
                              whale_threshold=args.whale_threshold,
                              max_count=args.count))


if __name__ == "__main__":
    main()
