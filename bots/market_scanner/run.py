#!/usr/bin/env python3
"""
Multi-Market Scanner
=====================
Find mispriced or high-opportunity markets across categories. Polls Gamma
for events, fetches midpoint/spread/OI for each, and scores by arbitrage
potential, liquidity, and volume.

APIs: Gamma (events by tag), CLOB (midpoint, book), Data API (OI).

Run:
    python -m bots.market_scanner.run
    python -m bots.market_scanner.run --tag 102892
    python -m bots.market_scanner.run --limit 15 --min-oi 1000
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

GAMMA_URL = "https://gamma-api.polymarket.com"
CLOB_URL = "https://clob.polymarket.com"


def fetch_events_with_markets(tag_id: int | None = None, limit: int = 20):
    from bots.polyclient.gamma import fetch_events
    return fetch_events(tag_id=tag_id, limit=limit)


def score_market(m, ev, clob_client, data_client) -> dict | None:
    """Score a market. Returns None if invalid."""
    raw = m.get("clobTokenIds", "[]")
    tokens = json.loads(raw) if isinstance(raw, str) else raw
    if len(tokens) != 2:
        return None
    condition_id = m.get("conditionId")
    if not condition_id:
        return None

    # Fetch midpoint for YES and NO
    mid_yes = clob_client.fetch_midpoint(tokens[0])
    mid_no = clob_client.fetch_midpoint(tokens[1])

    if mid_yes is None and mid_no is None:
        return None

    # Use midpoint or fallback to book
    if mid_yes is None:
        book = clob_client.fetch_book(tokens[0])
        mid_yes = _mid_from_book(book)
    if mid_no is None:
        book = clob_client.fetch_book(tokens[1])
        mid_no = _mid_from_book(book)

    mid_yes = mid_yes or 0.0
    mid_no = mid_no or 0.0

    # Arbitrage: YES + NO should ≈ 1.0
    sum_mid = mid_yes + mid_no
    arb_deviation = abs(1.0 - sum_mid)
    arb_score = arb_deviation * 100  # higher = more mispriced

    # Spread
    book_yes = clob_client.fetch_book(tokens[0])
    spread = _spread(book_yes)

    # OI
    oi = 0.0
    if condition_id:
        oi = data_client.fetch_open_interest(condition_id) or 0.0

    vol = float(m.get("volumeNum", 0) or m.get("volume", 0) or 0)
    label = (m.get("question") or ev.get("title", "?"))[:60]

    return {
        "label": label,
        "condition_id": condition_id,
        "mid_yes": mid_yes,
        "mid_no": mid_no,
        "sum": sum_mid,
        "arb_deviation": arb_deviation,
        "arb_score": arb_score,
        "spread": spread,
        "oi": oi,
        "volume": vol,
    }


def _mid_from_book(book: dict) -> float | None:
    bids = book.get("bids") or []
    asks = book.get("asks") or []
    if not bids and not asks:
        return None
    bb = float(bids[0]["price"]) if bids else 0.0
    ba = float(asks[0]["price"]) if asks else 1.0
    if bids and asks:
        return (bb + ba) / 2
    return bb if bids else ba


def _spread(book: dict) -> float | None:
    bids = book.get("bids") or []
    asks = book.get("asks") or []
    if not bids or not asks:
        return None
    return float(asks[0]["price"]) - float(bids[0]["price"])


def main():
    parser = argparse.ArgumentParser(description="Multi-Market Scanner")
    parser.add_argument("--tag", type=int, default=None,
                        help="Gamma tag_id (e.g. 102892 for 5M crypto)")
    parser.add_argument("--limit", type=int, default=10,
                        help="Max events to scan")
    parser.add_argument("--min-oi", type=float, default=0,
                        help="Min open interest to include")
    parser.add_argument("--sort", choices=["arb", "oi", "volume"], default="arb",
                        help="Sort by arb_score, oi, or volume")
    args = parser.parse_args()

    from bots.polyclient import clob as clob_client
    from bots.polyclient import data_api as data_client

    print("=" * 80)
    print("Multi-Market Scanner")
    print(f"Tag: {args.tag or 'all'} | Limit: {args.limit}")
    print("=" * 80)

    events = fetch_events_with_markets(tag_id=args.tag, limit=args.limit)

    results = []
    for ev in events:
        for m in ev.get("markets") or []:
            if not m.get("enableOrderBook"):
                continue
            try:
                s = score_market(m, ev, clob_client, data_client)
                if s and s["oi"] >= args.min_oi:
                    results.append(s)
            except Exception:
                continue

    # Sort
    key = {"arb": "arb_score", "oi": "oi", "volume": "volume"}[args.sort]
    results.sort(key=lambda r: r[key], reverse=True)

    print(f"\n  Found {len(results)} tradeable markets:\n")
    print(f"  {'#':>3}  {'Market':<50}  {'YES':>6}  {'NO':>6}  {'Sum':>6}  "
          f"{'Arb%':>6}  {'Spd':>6}  {'OI':>10}")
    print(f"  {'─' * 3}  {'─' * 50}  {'─' * 6}  {'─' * 6}  {'─' * 6}  "
          f"{'─' * 6}  {'─' * 6}  {'─' * 10}")

    for i, r in enumerate(results[:20], 1):
        arb_pct = f"{r['arb_deviation'] * 100:.2f}%"
        spread = f"{r['spread']:.3f}" if r["spread"] is not None else "—"
        oi = f"${r['oi']:,.0f}" if r["oi"] else "—"
        print(f"  {i:>3}  {r['label']:<50}  {r['mid_yes']:>6.3f}  {r['mid_no']:>6.3f}  "
              f"{r['sum']:>6.3f}  {arb_pct:>6}  {spread:>6}  {oi:>10}")

    if results:
        best_arb = max(results, key=lambda r: r["arb_score"])
        print(f"""
  Best arbitrage opportunity: {best_arb['label'][:50]}
    YES={best_arb['mid_yes']:.3f} + NO={best_arb['mid_no']:.3f} = {best_arb['sum']:.3f}
    Deviation from $1: {best_arb['arb_deviation']*100:.2f}%
""")


if __name__ == "__main__":
    main()
