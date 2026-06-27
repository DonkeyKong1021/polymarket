"""
Example 4 – Market Deep Dive
==============================
Combine multiple Data API endpoints to build a complete picture of
a single market: trades, open interest, top holders, and positions.

Endpoints used:
  GET /trades?market=<conditionId>        – recent trades
  GET /oi?market=<conditionId>            – open interest ($)
  GET /top-holders?market=<conditionId>   – biggest position holders
  GET /positions?user=<addr>              – one holder's positions

This is the kind of analysis you'd do before entering a market:
  "Who's trading this? How much money is in it? Who are the whales?"

Run:
    python 04_market_deep_dive.py
    python 04_market_deep_dive.py --event-id 16167
"""

import argparse
import json
from datetime import datetime, timezone

import httpx

DATA_URL = "https://data-api.polymarket.com"
GAMMA_URL = "https://gamma-api.polymarket.com"


def fetch_live_market() -> tuple[str, int, str]:
    """Auto-fetch a conditionId and eventId from a live, active market.

    Returns (condition_id, event_id, description).
    """
    with httpx.Client(timeout=30.0) as client:
        resp = client.get(f"{GAMMA_URL}/events", params={
            "active": "true", "closed": "false", "limit": 20,
        })
        resp.raise_for_status()
        events = resp.json()

    for ev in events:
        for m in ev.get("markets") or []:
            cid = m.get("conditionId")
            vol = float(m.get("volumeNum", 0) or m.get("volume", 0) or 0)
            if cid and vol > 100:
                label = m.get("question", ev.get("title", "?"))
                return cid, int(ev.get("id", 0)), label

    # Fallback: any market with a conditionId
    for ev in events:
        for m in ev.get("markets") or []:
            cid = m.get("conditionId")
            if cid:
                label = m.get("question", ev.get("title", "?"))
                return cid, int(ev.get("id", 0)), label

    raise SystemExit("No active market found!")


def fetch_trades(condition_id: str, limit: int = 10) -> list[dict]:
    with httpx.Client(timeout=30.0) as client:
        resp = client.get(f"{DATA_URL}/trades", params={
            "market": condition_id, "limit": limit,
        })
        resp.raise_for_status()
        return resp.json()


def fetch_open_interest(condition_id: str) -> float | None:
    with httpx.Client(timeout=30.0) as client:
        resp = client.get(f"{DATA_URL}/oi", params={"market": condition_id})
        if resp.status_code != 200:
            return None
        data = resp.json()
    if isinstance(data, list) and data:
        return data[0].get("value")
    return None


def fetch_top_holders(condition_id: str) -> list[dict]:
    with httpx.Client(timeout=30.0) as client:
        resp = client.get(f"{DATA_URL}/top-holders", params={"market": condition_id})
        if resp.status_code != 200:
            return []
        return resp.json()


def fetch_user_positions(user_addr: str, event_id: int | None = None) -> list[dict]:
    params: dict = {"user": user_addr, "limit": 5}
    if event_id:
        params["eventId"] = event_id
    with httpx.Client(timeout=30.0) as client:
        resp = client.get(f"{DATA_URL}/positions", params=params)
        if resp.status_code != 200:
            return []
        return resp.json()


def fmt_ts(ts: int | None) -> str:
    if not ts:
        return "?"
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%m/%d %H:%M")


def main():
    parser = argparse.ArgumentParser(description="Deep dive into a single market")
    parser.add_argument("--event-id", type=int, help="Event ID")
    parser.add_argument("--condition-id", type=str, help="Market condition ID")
    args = parser.parse_args()

    if args.condition_id:
        condition_id = args.condition_id
        event_id = args.event_id or 0
        label = f"Market {condition_id[:20]}..."
    elif args.event_id:
        # Look up condition_id from Gamma
        with httpx.Client(timeout=30.0) as client:
            resp = client.get(f"{GAMMA_URL}/events/{args.event_id}")
            resp.raise_for_status()
            ev = resp.json()
        markets = ev.get("markets") or []
        if not markets:
            raise SystemExit("Event has no markets!")
        condition_id = markets[0].get("conditionId", "")
        event_id = args.event_id
        label = ev.get("title", "?")
    else:
        print("No IDs given, auto-fetching from Gamma...\n")
        condition_id, event_id, label = fetch_live_market()

    print("=" * 70)
    print(f"Market Deep Dive: {label}")
    print(f"Condition ID: {condition_id}")
    print(f"Event ID:     {event_id}")
    print("=" * 70)

    # ── 1. Open Interest ──
    print("\n1. OPEN INTEREST")
    oi = fetch_open_interest(condition_id)
    if oi is not None:
        print(f"  ${oi:,.2f} total open interest")
    else:
        print("  (not available for this market)")

    # ── 2. Recent Trades ──
    print("\n2. RECENT TRADES (last 10)")
    trades = fetch_trades(condition_id, limit=10)
    if trades:
        print(f"  {'Time':>12}  {'Side':>4}  {'Outcome':>6}  {'Price':>7}  {'Size':>10}  {'Trader'}")
        print(f"  {'─' * 12}  {'─' * 4}  {'─' * 6}  {'─' * 7}  {'─' * 10}  {'─' * 20}")
        for t in trades:
            ts = fmt_ts(t.get("timestamp"))
            side = t.get("side", "?")
            outcome = t.get("outcome", "?")[:6]
            price = t.get("price", 0)
            size = t.get("size", 0)
            trader = t.get("name") or t.get("pseudonym") or "anon"
            print(f"  {ts:>12}  {side:>4}  {outcome:>6}  ${price:.3f}  {size:>10.2f}  {trader}")
    else:
        print("  No trades found.")

    # ── 3. Top Holders ──
    print("\n3. TOP HOLDERS")
    holders = fetch_top_holders(condition_id)
    if holders:
        print(f"  {'#':>3}  {'Trader':<25}  {'Position':>12}  {'Outcome':>8}")
        print(f"  {'─' * 3}  {'─' * 25}  {'─' * 12}  {'─' * 8}")
        for i, h in enumerate(holders[:10], 1):
            name = h.get("name") or h.get("pseudonym") or h.get("proxyWallet", "?")[:14]
            size = h.get("size", 0)
            outcome = h.get("outcome", "?")
            print(f"  {i:>3}  {name:<25}  {size:>12,.2f}  {outcome:>8}")
    else:
        print("  (top holders data not available)")

    # ── 4. Whale Check ──
    # Pick the top holder (or first trader) and show their positions
    whale_addr = None
    if holders:
        whale_addr = holders[0].get("proxyWallet")
    elif trades:
        whale_addr = trades[0].get("proxyWallet")

    if whale_addr:
        print(f"\n4. WHALE SPOTLIGHT: {whale_addr[:20]}...")
        positions = fetch_user_positions(whale_addr, event_id=event_id)
        if positions:
            for p in positions[:5]:
                title = p.get("title", "?")[:40]
                outcome = p.get("outcome", "?")
                size = p.get("size", 0)
                avg_price = p.get("avgPrice", 0)
                cur_value = p.get("currentValue", 0)
                pnl = p.get("cashPnl", 0)
                pnl_pct = p.get("percentPnl", 0)
                print(f"    {title}")
                print(f"      {outcome}: {size:,.2f} shares @ avg ${avg_price:.3f}  "
                      f"value=${cur_value:,.2f}  PnL=${pnl:+,.2f} ({pnl_pct:+.1f}%)")
        else:
            print("    (no positions data)")
    else:
        print("\n4. WHALE SPOTLIGHT")
        print("    (no traders found to spotlight)")

    # Summary
    print(f"""
{'=' * 70}
ENDPOINTS USED:
{'=' * 70}
  GET {DATA_URL}/trades?market=<conditionId>
    → Recent trades for a market

  GET {DATA_URL}/oi?market=<conditionId>
    → Open interest (total $ locked in the market)

  GET {DATA_URL}/top-holders?market=<conditionId>
    → Biggest position holders

  GET {DATA_URL}/positions?user=<address>
    → A specific user's positions across all markets

  GET {DATA_URL}/activity?user=<address>
    → Full on-chain activity (trades, splits, merges, redeems)
""")


if __name__ == "__main__":
    main()
