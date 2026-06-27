"""
Example 4 – Multi-Market Monitor
==================================
Subscribe to MULTIPLE markets on the CLOB WebSocket simultaneously
and display a real-time dashboard showing prices, spreads, and
trade counts across all of them.

This combines what you've learned:
  • Auto-discover markets via Gamma
  • Subscribe to multiple token IDs on one WebSocket connection
  • Track book and trade events per market
  • Dynamic subscribe/unsubscribe (add markets after connecting)

Useful for:
  • Scanning multiple markets for opportunities
  • Building a watchlist with live updates
  • Comparing activity across related markets

Run:
    python 04_multi_market_monitor.py
    python 04_multi_market_monitor.py --num-markets 5
    python 04_multi_market_monitor.py --count 100

Ctrl+C to stop.
"""

import argparse
import asyncio
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone

import httpx
import websockets

CLOB_WS = "wss://ws-subscriptions-clob.polymarket.com/ws/market"
GAMMA_URL = "https://gamma-api.polymarket.com"
CLOB_URL = "https://clob.polymarket.com"


@dataclass
class MarketState:
    """Track live state for one market."""
    label: str
    token_id: str
    best_bid: str = "—"
    best_ask: str = "—"
    spread: str = "—"
    trade_count: int = 0
    last_trade_price: str = "—"
    last_trade_side: str = ""
    last_update: str = ""
    book_updates: int = 0


def fetch_live_markets(num: int = 3) -> list[tuple[str, str]]:
    """Fetch multiple live markets. Returns [(token_id, label), ...]."""
    results = []
    with httpx.Client(timeout=30.0) as client:
        resp = client.get(f"{GAMMA_URL}/events", params={
            "active": "true", "closed": "false", "limit": 30,
        })
        resp.raise_for_status()
        events = resp.json()

        for ev in events:
            if len(results) >= num:
                break
            for m in ev.get("markets") or []:
                if len(results) >= num:
                    break
                if not m.get("enableOrderBook"):
                    continue
                raw = m.get("clobTokenIds", "[]")
                tokens = json.loads(raw) if isinstance(raw, str) else raw
                if not tokens:
                    continue
                try:
                    check = client.get(f"{CLOB_URL}/book", params={"token_id": tokens[0]})
                    if check.status_code == 200:
                        label = (m.get("question") or ev.get("title") or "?")[:50]
                        results.append((tokens[0], label))
                except Exception:
                    continue

    return results


def print_dashboard(states: dict[str, MarketState]):
    """Print the current state of all markets."""
    # Clear screen effect — print enough newlines to "refresh"
    print(f"\n  {'#':>2}  {'Market':<52}  {'Bid':>6}  {'Ask':>6}  {'Sprd':>6}  "
          f"{'Trades':>6}  {'Last':>6}  {'Books':>5}")
    print(f"  {'─' * 2}  {'─' * 52}  {'─' * 6}  {'─' * 6}  {'─' * 6}  "
          f"{'─' * 6}  {'─' * 6}  {'─' * 5}")

    for i, (token_id, state) in enumerate(states.items(), 1):
        side_marker = ""
        if state.last_trade_side == "BUY":
            side_marker = " ↑"
        elif state.last_trade_side == "SELL":
            side_marker = " ↓"

        print(f"  {i:>2}  {state.label:<52}  {state.best_bid:>6}  {state.best_ask:>6}  "
              f"{state.spread:>6}  {state.trade_count:>6}  "
              f"{state.last_trade_price:>6}{side_marker:<2}  {state.book_updates:>5}")


async def monitor(markets: list[tuple[str, str]], max_count: int = 0):
    """Connect and monitor multiple markets."""
    token_ids = [t for t, _ in markets]
    states: dict[str, MarketState] = {}
    for token_id, label in markets:
        states[token_id] = MarketState(label=label, token_id=token_id)

    subscribe_msg = json.dumps({
        "type": "MARKET",
        "assets_ids": token_ids,
    })

    print("=" * 108)
    print(f"Multi-Market Monitor — {len(markets)} markets")
    print("=" * 108)

    total_events = 0
    refresh_interval = 10  # Print dashboard every N events

    try:
        async with websockets.connect(CLOB_WS) as ws:
            await ws.send(subscribe_msg)
            print(f"\n  Subscribed to {len(token_ids)} tokens. Streaming...")

            print_dashboard(states)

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
                    asset_id = data.get("asset_id", "")
                    total_events += 1

                    state = states.get(asset_id)
                    if not state:
                        # Check price_changes which have asset_id nested
                        if event_type == "price_change":
                            changes = data.get("price_changes") or []
                            for c in changes:
                                aid = c.get("asset_id", "")
                                st = states.get(aid)
                                if st:
                                    st.best_bid = c.get("best_bid", st.best_bid)
                                    st.best_ask = c.get("best_ask", st.best_ask)
                                    try:
                                        bb = float(st.best_bid)
                                        ba = float(st.best_ask)
                                        st.spread = f"{ba - bb:.3f}"
                                    except (ValueError, TypeError):
                                        pass
                                    now = datetime.now(timezone.utc).strftime("%H:%M:%S")
                                    st.last_update = now
                        continue

                    now = datetime.now(timezone.utc).strftime("%H:%M:%S")
                    state.last_update = now

                    if event_type == "book":
                        bids = data.get("bids") or []
                        asks = data.get("asks") or []
                        state.best_bid = bids[0]["price"] if bids else "—"
                        state.best_ask = asks[0]["price"] if asks else "—"
                        state.book_updates += 1
                        try:
                            bb = float(state.best_bid)
                            ba = float(state.best_ask)
                            state.spread = f"{ba - bb:.3f}"
                        except (ValueError, TypeError):
                            state.spread = "—"

                    elif event_type == "last_trade_price":
                        state.trade_count += 1
                        state.last_trade_price = data.get("price", "—")
                        state.last_trade_side = data.get("side", "")

                    # Refresh dashboard periodically
                    if total_events % refresh_interval == 0:
                        print_dashboard(states)

                    if max_count > 0 and total_events >= max_count:
                        print(f"\n  Reached {max_count} events, stopping.")
                        stop = True
                        break
                if stop:
                    break

    except websockets.exceptions.ConnectionClosed as e:
        print(f"\n  Connection closed: {e}")
    except KeyboardInterrupt:
        pass

    # Final dashboard
    print(f"\n{'─' * 108}")
    print("  Final state:")
    print_dashboard(states)
    print(f"\n  Total WebSocket events: {total_events}")

    print(f"""
{'=' * 108}
HOW THIS WORKS:
  1. Fetched {len(markets)} live markets from Gamma
  2. Subscribed all their token IDs to ONE WebSocket connection
  3. Tracked book, price_change, and last_trade_price events per market

TO DYNAMICALLY ADD MORE MARKETS after connecting, send:
  {{
    "assets_ids": ["<new_token_id>"],
    "operation": "subscribe"
  }}

TO REMOVE a market:
  {{
    "assets_ids": ["<token_id>"],
    "operation": "unsubscribe"
  }}
""")


def main():
    parser = argparse.ArgumentParser(description="Monitor multiple markets via WebSocket")
    parser.add_argument("--num-markets", type=int, default=3, help="Number of markets to monitor")
    parser.add_argument("--count", type=int, default=0, help="Stop after N total events (0 = infinite)")
    args = parser.parse_args()

    print(f"Fetching {args.num_markets} live markets from Gamma...\n")
    markets = fetch_live_markets(args.num_markets)
    if not markets:
        raise SystemExit("No active markets found!")

    print(f"Found {len(markets)} markets:")
    for i, (tid, lbl) in enumerate(markets, 1):
        print(f"  {i}. {lbl}")
    print()

    asyncio.run(monitor(markets, max_count=args.count))


if __name__ == "__main__":
    main()
