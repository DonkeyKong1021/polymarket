"""
Example 1 – Fetch & Visualize an Order Book
=============================================
The CLOB (Central Limit Order Book) is Polymarket's *trading* API.
Unlike Gamma (read-only discovery), the CLOB is where orders live.

The good news: **reading** the order book is public — no auth needed.
You only need auth to *place* or *cancel* orders.

Key public endpoints on the CLOB:
  GET /book?token_id=...           → full order book (bids + asks)
  GET /midpoint?token_id=...       → midpoint price
  GET /price?token_id=...&side=... → price for BUY or SELL side

This example fetches a live order book and prints it as a visual
depth table so you can see how bids and asks are stacked.

How to get a token_id:
  1. Use the Gamma API to find an event/market
  2. The market's clobTokenIds field has [YES_token, NO_token]
  3. Pass either token to the CLOB endpoints

Run:
    python 01_order_book.py
    python 01_order_book.py --token-id <token_id>

If no token ID is given, we auto-fetch one from Gamma.
"""

import argparse
import json
import httpx

CLOB_URL = "https://clob.polymarket.com"
GAMMA_URL = "https://gamma-api.polymarket.com"


def fetch_live_token_id() -> tuple[str, str]:
    """Grab a YES token ID from a live Gamma event that has a real CLOB book.

    We validate each candidate against the CLOB /book endpoint because
    Gamma sometimes reports enableOrderBook=True for markets where the
    CLOB returns 404.

    Returns (token_id, description).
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
                # Validate token against CLOB
                token = tokens[0]
                try:
                    check = client.get(f"{CLOB_URL}/book", params={"token_id": token})
                    if check.status_code == 200:
                        label = m.get("question", ev.get("title", "unknown"))
                        return token, label
                except Exception:
                    continue

    raise SystemExit("No active market with a live CLOB order book found!")


def fetch_book(token_id: str) -> dict:
    """GET /book — returns bids, asks, and order book metadata.

    Returns an empty book on 404 (market closed or not yet live).
    """
    with httpx.Client(timeout=15.0) as client:
        resp = client.get(f"{CLOB_URL}/book", params={"token_id": token_id})
        if resp.status_code == 404:
            return {"bids": [], "asks": [], "tick_size": 0.01, "min_order_size": 0}
        resp.raise_for_status()
        return resp.json()


def print_book(book: dict, token_id: str, label: str = ""):
    """Pretty-print the order book as a depth table."""
    bids = book.get("bids") or []
    asks = book.get("asks") or []

    print("=" * 70)
    if label:
        print(f"Order Book: {label}")
    print(f"Token ID: {token_id[:40]}...")
    print(f"Tick size: {book.get('tick_size', '?')}   "
          f"Min order size: {book.get('min_order_size', '?')}")
    print("=" * 70)

    # Asks (sorted ascending — lowest ask first, print top-down reversed)
    display_asks = asks[:15]  # top 15 levels
    print(f"\n{'ASKS':>35}  (you BUY at these prices)")
    print(f"  {'Price':>10}  {'Size':>12}")
    print(f"  {'─' * 10}  {'─' * 12}")
    for level in reversed(display_asks):
        price = float(level.get("price", 0))
        size = float(level.get("size", 0))
        bar = "█" * min(int(size / 5), 30)
        print(f"  ${price:>9.4f}  {size:>12.2f}  {bar}")

    # Spread
    best_bid = float(bids[0]["price"]) if bids else None
    best_ask = float(asks[0]["price"]) if asks else None
    if best_bid is not None and best_ask is not None:
        spread = best_ask - best_bid
        mid = (best_ask + best_bid) / 2
        print(f"\n  {'── spread ──':>24}  ${spread:.4f}  (mid: ${mid:.4f})")
    print()

    # Bids (sorted descending — highest bid first)
    display_bids = bids[:15]
    print(f"{'BIDS':>35}  (you SELL at these prices)")
    print(f"  {'Price':>10}  {'Size':>12}")
    print(f"  {'─' * 10}  {'─' * 12}")
    for level in display_bids:
        price = float(level.get("price", 0))
        size = float(level.get("size", 0))
        bar = "█" * min(int(size / 5), 30)
        print(f"  ${price:>9.4f}  {size:>12.2f}  {bar}")

    # Summary
    total_bid_size = sum(float(b.get("size", 0)) for b in bids)
    total_ask_size = sum(float(a.get("size", 0)) for a in asks)
    print(f"\n  Total bid depth: {total_bid_size:,.2f} shares across {len(bids)} levels")
    print(f"  Total ask depth: {total_ask_size:,.2f} shares across {len(asks)} levels")

    # Dump raw JSON of the first few levels
    print("\n" + "=" * 70)
    print("Raw JSON (first 3 bids & asks):")
    print("=" * 70)
    print(json.dumps({
        "bids": bids[:3],
        "asks": asks[:3],
        "tick_size": book.get("tick_size"),
        "min_order_size": book.get("min_order_size"),
    }, indent=2))


def main():
    parser = argparse.ArgumentParser(description="Fetch & visualize a CLOB order book")
    parser.add_argument("--token-id", type=str, help="Token ID to fetch the book for")
    args = parser.parse_args()

    if args.token_id:
        token_id = args.token_id
        label = "(user-provided token)"
    else:
        print("No --token-id given, auto-fetching from Gamma...\n")
        token_id, label = fetch_live_token_id()

    book = fetch_book(token_id)
    print_book(book, token_id, label)


if __name__ == "__main__":
    main()
