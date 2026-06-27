"""
Example 1 – Trade History
==========================
The Data API tracks every trade on Polymarket.  You can query trades
by market (conditionId) or by user (wallet address).

Endpoint:
  GET https://data-api.polymarket.com/trades

Key params:
  market    – condition ID(s) to filter by (comma-separated)
  eventId   – event ID(s) to filter by
  user      – wallet address to filter by
  side      – BUY or SELL
  limit     – max results (up to 10000)
  offset    – pagination

Each trade includes:
  • side (BUY/SELL), price, size
  • outcome (Yes/No), title, slug
  • timestamp (unix seconds)
  • transactionHash (on-chain tx)
  • trader profile info (name, pseudonym)

This example auto-fetches a live market from Gamma, then pulls its
recent trades from the Data API.

Run:
    python 01_trade_history.py
    python 01_trade_history.py --event-id 16167
"""

import argparse
import json
from datetime import datetime, timezone

import httpx

DATA_URL = "https://data-api.polymarket.com"
GAMMA_URL = "https://gamma-api.polymarket.com"


def fetch_live_market() -> tuple[str, int, str]:
    """Auto-fetch a conditionId and eventId from a live Gamma market.

    Returns (condition_id, event_id, description).
    """
    with httpx.Client(timeout=30.0) as client:
        resp = client.get(f"{GAMMA_URL}/events", params={
            "active": "true", "closed": "false", "limit": 10,
        })
        resp.raise_for_status()
        events = resp.json()

    for ev in events:
        for m in ev.get("markets") or []:
            cid = m.get("conditionId")
            if cid and m.get("enableOrderBook"):
                label = m.get("question", ev.get("title", "?"))
                return cid, int(ev.get("id", 0)), label

    raise SystemExit("No active market found!")


def fetch_trades(
    event_id: int | None = None,
    condition_id: str | None = None,
    limit: int = 20,
) -> list[dict]:
    """Fetch recent trades from the Data API."""
    params: dict = {"limit": limit}
    if event_id:
        params["eventId"] = event_id
    elif condition_id:
        params["market"] = condition_id

    with httpx.Client(timeout=30.0) as client:
        resp = client.get(f"{DATA_URL}/trades", params=params)
        resp.raise_for_status()
        return resp.json()


def fmt_ts(ts: int | None) -> str:
    if not ts:
        return "?"
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def main():
    parser = argparse.ArgumentParser(description="Fetch trade history from Data API")
    parser.add_argument("--event-id", type=int, help="Event ID to fetch trades for")
    parser.add_argument("--condition-id", type=str, help="Market condition ID")
    parser.add_argument("--limit", type=int, default=20)
    args = parser.parse_args()

    if args.event_id:
        event_id = args.event_id
        condition_id = None
        label = f"Event #{event_id}"
    elif args.condition_id:
        event_id = None
        condition_id = args.condition_id
        label = f"Market {condition_id[:20]}..."
    else:
        print("No --event-id or --condition-id given, auto-fetching from Gamma...\n")
        condition_id, event_id, label = fetch_live_market()

    print("=" * 70)
    print(f"Trade History: {label}")
    print("=" * 70)

    trades = fetch_trades(event_id=event_id, condition_id=condition_id, limit=args.limit)
    print(f"\nFetched {len(trades)} trades.\n")

    if not trades:
        print("  No trades found for this market/event.")
        return

    # Table header
    print(f"  {'Time':>22}  {'Side':>4}  {'Outcome':>6}  {'Price':>7}  {'Size':>10}  {'Trader':>20}")
    print(f"  {'─' * 22}  {'─' * 4}  {'─' * 6}  {'─' * 7}  {'─' * 10}  {'─' * 20}")

    for t in trades:
        ts = fmt_ts(t.get("timestamp"))
        side = t.get("side", "?")
        outcome = t.get("outcome", "?")
        price = t.get("price", 0)
        size = t.get("size", 0)
        trader = t.get("name") or t.get("pseudonym") or t.get("proxyWallet", "?")[:12] + "..."

        side_color = "BUY " if side == "BUY" else "SELL"
        print(f"  {ts:>22}  {side_color:>4}  {outcome:>6}  ${price:>6.3f}  {size:>10.2f}  {trader:>20}")

    # Summary stats
    buys = [t for t in trades if t.get("side") == "BUY"]
    sells = [t for t in trades if t.get("side") == "SELL"]
    total_volume = sum(t.get("size", 0) * t.get("price", 0) for t in trades)

    print(f"\n{'─' * 70}")
    print(f"  Summary ({len(trades)} trades):")
    print(f"    Buys:   {len(buys):>5}    Sells:  {len(sells):>5}")
    print(f"    Volume: ${total_volume:>10,.2f}")

    # Dump raw JSON of first trade
    if trades:
        print(f"\n{'=' * 70}")
        print("Raw JSON (first trade — so you can see every field):")
        print("=" * 70)
        print(json.dumps(trades[0], indent=2))


if __name__ == "__main__":
    main()
