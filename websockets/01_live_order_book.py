"""
Example 1 – Live Order Book via WebSocket
===========================================
Connect to the CLOB WebSocket and stream real-time order book updates.

The CLOB WebSocket is the fastest way to track market changes — you get
pushed updates instead of polling.

WebSocket URL:
  wss://ws-subscriptions-clob.polymarket.com/ws/

Channel: MARKET (public, no auth needed)

To subscribe, send a JSON message after connecting:
  {
    "type": "MARKET",
    "assets_ids": ["<token_id_1>", "<token_id_2>", ...]
  }

Message types you'll receive:
  • "book"             — full order book snapshot (bids + asks)
  • "price_change"     — individual price level update
  • "last_trade_price" — a trade just happened
  • "tick_size_change" — tick size changed

Run:
    python 01_live_order_book.py
    python 01_live_order_book.py --token-id <id>
    python 01_live_order_book.py --count 20         # stop after 20 messages

Ctrl+C to stop.
"""

import argparse
import asyncio
import json

import httpx
import websockets

CLOB_WS = "wss://ws-subscriptions-clob.polymarket.com/ws/market"
GAMMA_URL = "https://gamma-api.polymarket.com"
CLOB_URL = "https://clob.polymarket.com"


def fetch_live_token() -> tuple[str, str]:
    """Auto-fetch a YES token from a live market with an active CLOB book."""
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
                if not tokens:
                    continue
                try:
                    check = client.get(f"{CLOB_URL}/book", params={"token_id": tokens[0]})
                    if check.status_code == 200:
                        label = m.get("question", ev.get("title", "?"))
                        return tokens[0], label
                except Exception:
                    continue

    raise SystemExit("No active market with a live CLOB order book found!")


def format_book(data: dict) -> str:
    """Format a book message into a readable summary."""
    bids = data.get("bids") or []
    asks = data.get("asks") or []
    best_bid = bids[0]["price"] if bids else "—"
    best_ask = asks[0]["price"] if asks else "—"
    total_bid = sum(float(b.get("size", 0)) for b in bids)
    total_ask = sum(float(a.get("size", 0)) for a in asks)
    return (f"  BOOK  │ bid={best_bid:>6} ({len(bids)} lvls, {total_bid:,.0f} shares) │ "
            f"ask={best_ask:>6} ({len(asks)} lvls, {total_ask:,.0f} shares)")


def format_price_change(data: dict) -> str:
    """Format a price_change message."""
    changes = data.get("price_changes") or []
    parts = []
    for c in changes[:3]:
        side = c.get("side", "?")
        price = c.get("price", "?")
        size = c.get("size", "?")
        best_bid = c.get("best_bid", "?")
        best_ask = c.get("best_ask", "?")
        parts.append(f"{side} ${price} size={size} (bb={best_bid} ba={best_ask})")
    return f"  ΔPRC  │ {' │ '.join(parts)}"


def format_trade(data: dict) -> str:
    """Format a last_trade_price message."""
    price = data.get("price", "?")
    size = data.get("size", "?")
    side = data.get("side", "?")
    return f"  TRADE │ {side} ${price} × {size} shares"


def format_message(data: dict) -> str:
    """Format any WebSocket message."""
    event_type = data.get("event_type", "unknown")
    if event_type == "book":
        return format_book(data)
    elif event_type == "price_change":
        return format_price_change(data)
    elif event_type == "last_trade_price":
        return format_trade(data)
    elif event_type == "tick_size_change":
        old = data.get("old_tick_size", "?")
        new = data.get("new_tick_size", "?")
        return f"  TICK  │ tick size changed: {old} → {new}"
    else:
        return f"  {event_type:>5} │ {json.dumps(data)[:80]}..."


async def stream_book(token_id: str, label: str, max_count: int = 0):
    """Connect to the CLOB WebSocket and stream market updates."""
    print("=" * 70)
    print(f"Live Order Book Stream: {label}")
    print(f"Token: {token_id[:50]}...")
    print(f"Connecting to {CLOB_WS}")
    print("=" * 70)

    subscribe_msg = json.dumps({
        "type": "MARKET",
        "assets_ids": [token_id],
    })

    count = 0
    try:
        async with websockets.connect(CLOB_WS) as ws:
            await ws.send(subscribe_msg)
            print(f"\n  Subscribed to market channel. Waiting for messages...\n")
            print(f"  {'#':>4}  {'Type':<20}  Details")
            print(f"  {'─' * 4}  {'─' * 20}  {'─' * 45}")

            async for raw_msg in ws:
                if not raw_msg or not raw_msg.strip():
                    continue
                try:
                    parsed = json.loads(raw_msg)
                except json.JSONDecodeError:
                    continue

                # Messages can arrive as a single dict or a list of dicts
                messages = parsed if isinstance(parsed, list) else [parsed]
                for data in messages:
                    if not isinstance(data, dict):
                        continue
                    count += 1
                    event_type = data.get("event_type", "unknown")
                    formatted = format_message(data)
                    print(f"  {count:>4}  {event_type:<20}{formatted}")

                    if max_count > 0 and count >= max_count:
                        print(f"\n  Reached {max_count} messages, stopping.")
                        break
                else:
                    continue
                break  # inner break hit max_count

    except websockets.exceptions.ConnectionClosed as e:
        print(f"\n  Connection closed: {e}")
    except KeyboardInterrupt:
        print(f"\n  Stopped after {count} messages.")

    print(f"""
{'=' * 70}
WHAT YOU SAW:
  • "book" messages     — full order book snapshots (sent on first
                          subscribe and whenever a trade affects the book)
  • "price_change"      — a price level was added/modified/removed
  • "last_trade_price"  — a trade was matched
  • "tick_size_change"  — tick size changed (rare)
{'=' * 70}
""")


def main():
    parser = argparse.ArgumentParser(description="Stream live order book via WebSocket")
    parser.add_argument("--token-id", type=str, help="Token ID to subscribe to")
    parser.add_argument("--count", type=int, default=0, help="Stop after N messages (0 = infinite)")
    args = parser.parse_args()

    if args.token_id:
        token_id = args.token_id
        label = "(user-provided token)"
    else:
        print("No --token-id given, auto-fetching from Gamma...\n")
        token_id, label = fetch_live_token()

    asyncio.run(stream_book(token_id, label, max_count=args.count))


if __name__ == "__main__":
    main()
