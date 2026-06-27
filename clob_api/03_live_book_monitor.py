"""
Example 3 – Live Book Monitor
===============================
Poll the CLOB order book every few seconds and display changes in
real time.  This is useful for watching how a market moves — you can
see orders being placed/cancelled and the spread tightening/widening.

This uses plain HTTP polling (GET /book + GET /midpoint).
For true real-time streaming, Polymarket offers a WebSocket:
  wss://ws-subscriptions-clob.polymarket.com/ws/
  Channel: "market" (public, no auth)

But polling is simpler to understand first, and perfectly fine for
learning how the book behaves.

Run:
    python 03_live_book_monitor.py                       # auto-pick a market
    python 03_live_book_monitor.py --token-id <id>       # specific token
    python 03_live_book_monitor.py --interval 2          # poll every 2 sec
    python 03_live_book_monitor.py --count 20            # 20 snapshots then stop

Ctrl+C to stop.
"""

import argparse
import json
import time
from datetime import datetime, timezone

import httpx

CLOB_URL = "https://clob.polymarket.com"
GAMMA_URL = "https://gamma-api.polymarket.com"


def fetch_live_token_id() -> tuple[str, str]:
    """Auto-fetch a YES token from a live market.

    Validates against the CLOB /book endpoint to avoid 404s.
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
                if not tokens:
                    continue
                try:
                    check = client.get(f"{CLOB_URL}/book", params={"token_id": tokens[0]})
                    if check.status_code == 200:
                        return tokens[0], m.get("question", ev.get("title", "?"))
                except Exception:
                    continue

    raise SystemExit("No active market with a live CLOB order book found!")


def snapshot(token_id: str) -> dict:
    """Fetch book + midpoint in one go."""
    with httpx.Client(timeout=10.0) as client:
        book_resp = client.get(f"{CLOB_URL}/book", params={"token_id": token_id})
        book_resp.raise_for_status()
        book = book_resp.json()

        mid_resp = client.get(f"{CLOB_URL}/midpoint", params={"token_id": token_id})
        mid = None
        if mid_resp.status_code == 200:
            mid = mid_resp.json().get("mid")

    bids = book.get("bids") or []
    asks = book.get("asks") or []
    best_bid = float(bids[0]["price"]) if bids else None
    best_ask = float(asks[0]["price"]) if asks else None
    spread = (best_ask - best_bid) if (best_ask and best_bid) else None
    total_bid_size = sum(float(b.get("size", 0)) for b in bids)
    total_ask_size = sum(float(a.get("size", 0)) for a in asks)

    return {
        "time": datetime.now(timezone.utc).strftime("%H:%M:%S"),
        "mid": float(mid) if mid else None,
        "best_bid": best_bid,
        "best_ask": best_ask,
        "spread": spread,
        "bid_levels": len(bids),
        "ask_levels": len(asks),
        "bid_depth": total_bid_size,
        "ask_depth": total_ask_size,
    }


def print_header():
    print(f"  {'Time':>8}  {'Mid':>8}  {'Bid':>8}  {'Ask':>8}  "
          f"{'Spread':>8}  {'BidDep':>8}  {'AskDep':>8}  {'Δ Mid':>8}")
    print(f"  {'─' * 8}  {'─' * 8}  {'─' * 8}  {'─' * 8}  "
          f"{'─' * 8}  {'─' * 8}  {'─' * 8}  {'─' * 8}")


def fmt(val: float | None, prefix: str = "$") -> str:
    return f"{prefix}{val:.4f}" if val is not None else "    N/A "


def main():
    parser = argparse.ArgumentParser(description="Poll CLOB book in real time")
    parser.add_argument("--token-id", type=str, help="Token ID to monitor")
    parser.add_argument("--interval", type=float, default=5.0, help="Seconds between polls (default: 5)")
    parser.add_argument("--count", type=int, default=0, help="Number of snapshots (0 = infinite)")
    args = parser.parse_args()

    if args.token_id:
        token_id = args.token_id
        label = "(user-provided token)"
    else:
        print("No --token-id given, auto-fetching from Gamma...\n")
        token_id, label = fetch_live_token_id()

    print("=" * 80)
    print(f"Live Book Monitor: {label}")
    print(f"Token: {token_id[:50]}...")
    print(f"Polling every {args.interval}s — Ctrl+C to stop")
    print("=" * 80)

    print_header()

    prev_mid = None
    i = 0
    try:
        while True:
            snap = snapshot(token_id)
            mid = snap["mid"]

            # Compute delta
            delta = None
            delta_str = "        "
            if mid is not None and prev_mid is not None:
                delta = mid - prev_mid
                sign = "+" if delta >= 0 else ""
                delta_str = f"{sign}{delta:.4f}"

            print(f"  {snap['time']:>8}  {fmt(mid):>8}  {fmt(snap['best_bid']):>8}  "
                  f"{fmt(snap['best_ask']):>8}  {fmt(snap['spread']):>8}  "
                  f"{snap['bid_depth']:>8.0f}  {snap['ask_depth']:>8.0f}  "
                  f"{delta_str:>8}")

            prev_mid = mid
            i += 1
            if args.count > 0 and i >= args.count:
                break
            time.sleep(args.interval)

    except KeyboardInterrupt:
        print(f"\n\nStopped after {i} snapshots.")

    print(f"""
NOTE: This example uses HTTP polling (GET /book every {args.interval}s).
For real-time streaming, Polymarket offers a WebSocket:
  wss://ws-subscriptions-clob.polymarket.com/ws/
  Channel: "market" — sends order book updates as they happen.
""")


if __name__ == "__main__":
    main()
