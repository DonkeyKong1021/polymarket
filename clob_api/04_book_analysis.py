"""
Example 4 – Order Book Analysis
=================================
Goes beyond raw data to compute useful metrics from the book:

  1. Depth         — total $ available at each price level
  2. Liquidity     — how much you can buy/sell before moving price X%
  3. Imbalance     — bid vs ask volume ratio (signals directional pressure)
  4. VWAP          — volume-weighted average price (simulated fill price)

These are the same metrics real market makers and traders use to
decide whether a market is liquid enough to trade and which direction
the book is leaning.

Run:
    python 04_book_analysis.py
    python 04_book_analysis.py --token-id <id>
"""

import argparse
import json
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


def fetch_book(token_id: str) -> dict:
    """Returns an empty book on 404 (market closed or not yet live)."""
    with httpx.Client(timeout=15.0) as client:
        resp = client.get(f"{CLOB_URL}/book", params={"token_id": token_id})
        if resp.status_code == 404:
            return {"bids": [], "asks": [], "tick_size": 0.01, "min_order_size": 0}
        resp.raise_for_status()
        return resp.json()


# ── Analysis functions ────────────────────────────────────


def depth_table(levels: list[dict], side: str) -> list[dict]:
    """Build a cumulative depth table from bid or ask levels."""
    rows = []
    cumulative_size = 0.0
    cumulative_value = 0.0
    for lv in levels:
        price = float(lv["price"])
        size = float(lv["size"])
        value = price * size
        cumulative_size += size
        cumulative_value += value
        rows.append({
            "price": price,
            "size": size,
            "value": value,
            "cum_size": cumulative_size,
            "cum_value": cumulative_value,
        })
    return rows


def liquidity_to_move(levels: list[dict], pct: float, reference_price: float) -> float:
    """How many shares you'd need to consume to move the price by `pct`%.

    For asks: how much buying pushes the price up by pct% from reference.
    For bids: how much selling pushes the price down by pct% from reference.
    """
    target = reference_price * (1 + pct / 100)
    consumed = 0.0
    for lv in levels:
        price = float(lv["price"])
        size = float(lv["size"])
        if price > target:
            break
        consumed += size
    return consumed


def imbalance_ratio(bids: list[dict], asks: list[dict], levels: int = 5) -> float | None:
    """Bid/ask imbalance over the top N levels.

    > 1.0 = more bid pressure (bullish)
    < 1.0 = more ask pressure (bearish)
    = 1.0 = balanced
    """
    bid_vol = sum(float(b.get("size", 0)) for b in bids[:levels])
    ask_vol = sum(float(a.get("size", 0)) for a in asks[:levels])
    if ask_vol == 0:
        return None
    return bid_vol / ask_vol


def vwap(levels: list[dict], max_size: float) -> float | None:
    """Volume-weighted average price to fill `max_size` shares.

    Simulates walking through the book to fill an order.
    """
    filled = 0.0
    cost = 0.0
    for lv in levels:
        price = float(lv["price"])
        size = float(lv["size"])
        take = min(size, max_size - filled)
        cost += price * take
        filled += take
        if filled >= max_size:
            break
    if filled == 0:
        return None
    return cost / filled


def main():
    parser = argparse.ArgumentParser(description="Analyze a CLOB order book")
    parser.add_argument("--token-id", type=str, help="Token ID to analyze")
    args = parser.parse_args()

    if args.token_id:
        token_id = args.token_id
        label = "(user-provided token)"
    else:
        print("No --token-id given, auto-fetching from Gamma...\n")
        token_id, label = fetch_live_token_id()

    book = fetch_book(token_id)
    bids = book.get("bids") or []
    asks = book.get("asks") or []

    best_bid = float(bids[0]["price"]) if bids else 0
    best_ask = float(asks[0]["price"]) if asks else 0
    mid = (best_bid + best_ask) / 2 if (bids and asks) else 0

    print("=" * 70)
    print(f"Book Analysis: {label}")
    print(f"Token: {token_id[:50]}...")
    print("=" * 70)

    # ── 1. Depth table ──
    print("\n1. DEPTH TABLE (asks — top 10 levels)")
    print(f"  {'Price':>8}  {'Size':>10}  {'Value($)':>10}  {'Cum Size':>10}  {'Cum Value':>10}")
    print(f"  {'─' * 8}  {'─' * 10}  {'─' * 10}  {'─' * 10}  {'─' * 10}")
    ask_depth = depth_table(asks, "ask")
    for row in ask_depth[:10]:
        print(f"  ${row['price']:.4f}  {row['size']:>10.2f}  ${row['value']:>9.2f}  "
              f"{row['cum_size']:>10.2f}  ${row['cum_value']:>9.2f}")

    print(f"\n  DEPTH TABLE (bids — top 10 levels)")
    print(f"  {'Price':>8}  {'Size':>10}  {'Value($)':>10}  {'Cum Size':>10}  {'Cum Value':>10}")
    print(f"  {'─' * 8}  {'─' * 10}  {'─' * 10}  {'─' * 10}  {'─' * 10}")
    bid_depth = depth_table(bids, "bid")
    for row in bid_depth[:10]:
        print(f"  ${row['price']:.4f}  {row['size']:>10.2f}  ${row['value']:>9.2f}  "
              f"{row['cum_size']:>10.2f}  ${row['cum_value']:>9.2f}")

    # ── 2. Liquidity ──
    print("\n2. LIQUIDITY (shares needed to move price by X%)")
    if asks and mid > 0:
        for pct in [1, 2, 5, 10]:
            shares = liquidity_to_move(asks, pct, mid)
            print(f"  Move price +{pct}% from mid (${mid:.4f} → ${mid * (1 + pct/100):.4f}): "
                  f"{shares:,.0f} shares")
    else:
        print("  (Not enough data)")

    # ── 3. Imbalance ──
    print("\n3. BID/ASK IMBALANCE")
    for n in [3, 5, 10]:
        ratio = imbalance_ratio(bids, asks, levels=n)
        if ratio is not None:
            direction = "BID pressure (bullish)" if ratio > 1.1 else (
                "ASK pressure (bearish)" if ratio < 0.9 else "Balanced")
            print(f"  Top {n:2d} levels: ratio = {ratio:.3f}  → {direction}")
        else:
            print(f"  Top {n:2d} levels: N/A")

    # ── 4. VWAP ──
    print("\n4. VWAP (simulated fill price for a market order)")
    if asks:
        for size in [10, 50, 100, 500]:
            v = vwap(asks, size)
            if v is not None:
                slippage = ((v - best_ask) / best_ask * 100) if best_ask > 0 else 0
                print(f"  BUY  {size:>5} shares: VWAP = ${v:.4f}  "
                      f"(slippage from best ask: {slippage:+.2f}%)")
    if bids:
        for size in [10, 50, 100, 500]:
            v = vwap(bids, size)
            if v is not None:
                slippage = ((best_bid - v) / best_bid * 100) if best_bid > 0 else 0
                print(f"  SELL {size:>5} shares: VWAP = ${v:.4f}  "
                      f"(slippage from best bid: {slippage:+.2f}%)")

    # Summary
    total_bid = sum(float(b.get("size", 0)) for b in bids)
    total_ask = sum(float(a.get("size", 0)) for a in asks)
    print(f"""
{'=' * 70}
SUMMARY
{'=' * 70}
  Best bid / ask  : ${best_bid:.4f} / ${best_ask:.4f}
  Spread          : ${best_ask - best_bid:.4f}
  Midpoint        : ${mid:.4f}
  Total bid depth : {total_bid:,.0f} shares across {len(bids)} levels
  Total ask depth : {total_ask:,.0f} shares across {len(asks)} levels

WHAT THIS TELLS YOU:
  • Depth     = how thick the book is (more depth = harder to move price)
  • Liquidity = can you fill a large order without moving price too much?
  • Imbalance = which side has more weight? (predicts short-term direction)
  • VWAP      = your actual fill price for a market order of size N
  • Slippage  = how much worse than best price you get for a large order
""")


if __name__ == "__main__":
    main()
