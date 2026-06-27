#!/usr/bin/env python3
"""
YES/NO Arbitrage Bot
=====================
When YES + NO midpoint prices sum to < $1.00, buy both sides for guaranteed
profit at resolution. Pure arbitrage: one outcome always pays $1.

APIs: Gamma (find markets) → CLOB (midpoint/book) → CLOB POST order (live).

Run:
    python -m bots.arbitrage.run --dry-run
    python -m bots.arbitrage.run --dry-run --threshold 0.02
    python -m bots.arbitrage.run  # LIVE - requires POLYMARKET_KEY, etc.
"""

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


def scan_for_arb(
    min_edge: float = 0.01,
    limit: int = 20,
):
    """Scan Gamma events for arb opportunities. Returns list of candidates."""
    from bots.polyclient.gamma import fetch_events
    from bots.polyclient.clob import fetch_midpoint, fetch_book, best_bid, best_ask

    events = fetch_events(limit=limit)
    candidates = []

    for ev in events:
        for m in ev.get("markets") or []:
            if not m.get("enableOrderBook"):
                continue
            raw = m.get("clobTokenIds", "[]")
            tokens = json.loads(raw) if isinstance(raw, str) else raw
            if len(tokens) != 2:
                continue

            mid_yes = fetch_midpoint(tokens[0])
            mid_no = fetch_midpoint(tokens[1])

            if mid_yes is None or mid_no is None:
                book_yes = fetch_book(tokens[0])
                book_no = fetch_book(tokens[1])
                ba_yes = best_ask(book_yes)
                bb_yes = best_bid(book_yes)
                ba_no = best_ask(book_no)
                bb_no = best_bid(book_no)
                if mid_yes is None and ba_yes is not None:
                    mid_yes = (ba_yes + (bb_yes or ba_yes)) / 2
                elif mid_yes is None and bb_yes is not None:
                    mid_yes = bb_yes
                if mid_no is None and ba_no is not None:
                    mid_no = (ba_no + (bb_no or ba_no)) / 2
                elif mid_no is None and bb_no is not None:
                    mid_no = bb_no

            if mid_yes is None or mid_no is None:
                continue

            total = mid_yes + mid_no
            edge = 1.0 - total  # positive = arb opportunity
            if edge >= min_edge:
                label = (m.get("question") or ev.get("title", "?"))[:60]
                candidates.append({
                    "label": label,
                    "condition_id": m.get("conditionId"),
                    "yes_token": tokens[0],
                    "no_token": tokens[1],
                    "mid_yes": mid_yes,
                    "mid_no": mid_no,
                    "total": total,
                    "edge": edge,
                })

    return candidates


def place_arb_orders(candidate: dict, size: float, dry_run: bool) -> bool:
    """Place buy orders on both YES and NO. Returns success."""
    if dry_run:
        print(f"  [DRY-RUN] Would buy YES @ {candidate['mid_yes']:.4f} x {size}")
        print(f"  [DRY-RUN] Would buy NO  @ {candidate['mid_no']:.4f} x {size}")
        return True

    key = os.environ.get("POLYMARKET_PRIVATE_KEY")
    funder = os.environ.get("POLYMARKET_FUNDER")
    if not key or not funder:
        print("  ERROR: Set POLYMARKET_PRIVATE_KEY and POLYMARKET_FUNDER for live trading.")
        return False

    try:
        from py_clob_client.client import ClobClient
        from py_clob_client.clob_types import OrderArgs, OrderType
        from py_clob_client.order_builder.constants import BUY

        host = "https://clob.polymarket.com"
        chain_id = 137
        client = ClobClient(host, key=key, chain_id=chain_id, signature_type=1, funder=funder)
        client.set_api_creds(client.create_or_derive_api_creds())

        # Buy YES
        order_yes = OrderArgs(
            price=round(candidate["mid_yes"], 2),
            size=size,
            side=BUY,
            token_id=candidate["yes_token"],
        )
        resp_yes = client.post_order(client.create_order(order_yes), OrderType.GTC)
        if not resp_yes.get("success", True):
            print(f"  YES order failed: {resp_yes.get('errorMsg', 'unknown')}")
            return False

        # Buy NO
        order_no = OrderArgs(
            price=round(candidate["mid_no"], 2),
            size=size,
            side=BUY,
            token_id=candidate["no_token"],
        )
        resp_no = client.post_order(client.create_order(order_no), OrderType.GTC)
        if not resp_no.get("success", True):
            print(f"  NO order failed: {resp_no.get('errorMsg', 'unknown')}")
            return False

        print(f"  Placed YES + NO orders, size={size}")
        return True
    except ImportError:
        print("  ERROR: pip install py-clob-client for live trading.")
        return False
    except Exception as e:
        print(f"  ERROR: {e}")
        return False


def main():
    parser = argparse.ArgumentParser(description="YES/NO Arbitrage Bot")
    parser.add_argument("--dry-run", action="store_true",
                        help="Scan only, do not place orders")
    parser.add_argument("--threshold", type=float, default=0.01,
                        help="Min edge (1 - yes - no) to act, e.g. 0.01 = 1%%")
    parser.add_argument("--limit", type=int, default=20,
                        help="Max events to scan")
    parser.add_argument("--size", type=float, default=10.0,
                        help="Order size (shares) per side when live")
    args = parser.parse_args()

    if not args.dry_run:
        print("  LIVE MODE. Set POLYMARKET_PRIVATE_KEY and POLYMARKET_FUNDER.")
        print("  Use --dry-run to scan only.\n")

    print("=" * 70)
    print("YES/NO Arbitrage Scanner")
    print(f"Min edge: {args.threshold*100:.2f}% | Mode: {'dry-run' if args.dry_run else 'LIVE'}")
    print("=" * 70)

    candidates = scan_for_arb(min_edge=args.threshold, limit=args.limit)

    if not candidates:
        print("\n  No arbitrage opportunities found.")
        return

    print(f"\n  Found {len(candidates)} opportunities:\n")
    print(f"  {'#':>2}  {'Market':<45}  {'YES':>6}  {'NO':>6}  {'Sum':>6}  {'Edge':>8}")
    print(f"  {'─' * 2}  {'─' * 45}  {'─' * 6}  {'─' * 6}  {'─' * 6}  {'─' * 8}")

    for i, c in enumerate(candidates[:10], 1):
        print(f"  {i:>2}  {c['label']:<45}  {c['mid_yes']:>6.3f}  {c['mid_no']:>6.3f}  "
              f"{c['total']:>6.3f}  {c['edge']*100:>7.2f}%")

    best = candidates[0]
    print(f"""
  Best: {best['label'][:50]}
    YES={best['mid_yes']:.3f} + NO={best['mid_no']:.3f} = {best['total']:.3f}
    Edge: {best['edge']*100:.2f}% (profit per $1 invested when resolved)
""")

    if args.dry_run:
        print("  Use without --dry-run to place orders (requires wallet config).")
        return

    # Live: place orders on best opportunity
    print("  Placing orders on best opportunity...")
    success = place_arb_orders(best, args.size, dry_run=False)
    if success:
        print("  Done.")
    else:
        sys.exit(1)


if __name__ == "__main__":
    main()
