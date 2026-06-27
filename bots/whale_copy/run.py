#!/usr/bin/env python3
"""
Whale Copy-Trading Bot
======================
Mirror positions of top PnL traders from the leaderboard. Fetches their
positions and places scaled buy orders at midpoint or best ask.

APIs: Data API /v1/leaderboard, /positions → CLOB POST order.

Run:
    python -m bots.whale_copy.run --dry-run
    python -m bots.whale_copy.run --dry-run --top 3 --scale 0.1
    python -m bots.whale_copy.run  # LIVE
"""

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


def fetch_whale_positions(top_n: int = 3, min_position_size: float = 10.0) -> list[dict]:
    """Get positions from top N leaderboard whales. Returns list of {asset, size, outcome, ...}."""
    from bots.polyclient.data_api import fetch_leaderboard, fetch_user_positions

    leaders = fetch_leaderboard(order_by="PNL", time_period="WEEK", limit=top_n)
    all_positions = []

    for entry in leaders:
        wallet = entry.get("proxyWallet")
        if not wallet:
            continue
        positions = fetch_user_positions(user=wallet, limit=20)
        for p in positions:
            size = float(p.get("size", 0) or 0)
            if size < min_position_size:
                continue
            asset = p.get("asset")  # token_id for CLOB
            if not asset:
                continue
            all_positions.append({
                "asset": asset,
                "size": size,
                "outcome": p.get("outcome", "?"),
                "avg_price": float(p.get("avgPrice", 0) or 0),
                "title": (p.get("title") or "?")[:50],
                "trader": entry.get("userName") or wallet[:12] + "...",
            })

    return all_positions


def place_copy_orders(positions: list[dict], scale: float, max_per_order: float, dry_run: bool) -> int:
    """Place buy orders for each position. Returns success count."""
    if dry_run:
        for p in positions[:5]:
            scaled = min(p["size"] * scale, max_per_order)
            print(f"  [DRY-RUN] {p['title']}: {p['outcome']} x {scaled:.1f} @ ~{p['avg_price']:.3f}")
        return len(positions)

    key = os.environ.get("POLYMARKET_PRIVATE_KEY")
    funder = os.environ.get("POLYMARKET_FUNDER")
    if not key or not funder:
        print("  ERROR: Set POLYMARKET_PRIVATE_KEY and POLYMARKET_FUNDER")
        return 0

    try:
        from py_clob_client.client import ClobClient
        from py_clob_client.clob_types import OrderArgs, OrderType
        from py_clob_client.order_builder.constants import BUY
        from bots.polyclient.clob import fetch_midpoint
    except ImportError:
        print("  ERROR: pip install py-clob-client")
        return 0

    client = ClobClient(
        "https://clob.polymarket.com",
        key=key,
        chain_id=137,
        signature_type=1,
        funder=funder,
    )
    client.set_api_creds(client.create_or_derive_api_creds())

    success = 0
    for p in positions:
        scaled = min(p["size"] * scale, max_per_order)
        if scaled < 0.1:
            continue
        token_id = p["asset"]
        price = fetch_midpoint(token_id) or p["avg_price"] or 0.5
        price = round(price, 2)
        if price <= 0 or price >= 1:
            continue

        try:
            order_args = OrderArgs(price=price, size=scaled, side=BUY, token_id=token_id)
            signed = client.create_order(order_args)
            resp = client.post_order(signed, OrderType.GTC)
            if resp.get("success", True):
                success += 1
                print(f"  Placed: {p['title'][:40]} {p['outcome']} x {scaled:.1f} @ {price}")
            else:
                print(f"  Failed: {p['title'][:40]} - {resp.get('errorMsg', '?')}")
        except Exception as e:
            print(f"  Error: {p['title'][:40]} - {e}")

    return success


def main():
    parser = argparse.ArgumentParser(description="Whale Copy-Trading Bot")
    parser.add_argument("--dry-run", action="store_true", help="Show positions, do not place orders")
    parser.add_argument("--top", type=int, default=3, help="Number of top whales to copy")
    parser.add_argument("--scale", type=float, default=0.1,
                        help="Scale factor for position size (0.1 = 10%% of whale)")
    parser.add_argument("--max-per-order", type=float, default=50.0,
                        help="Max shares per order")
    parser.add_argument("--min-position", type=float, default=10.0,
                        help="Min whale position size to consider")
    args = parser.parse_args()

    print("=" * 70)
    print("Whale Copy-Trading Bot")
    print(f"Top {args.top} whales (by weekly PnL) | Scale: {args.scale*100:.0f}% | Mode: {'dry-run' if args.dry_run else 'LIVE'}")
    print("=" * 70)

    positions = fetch_whale_positions(top_n=args.top, min_position_size=args.min_position)

    if not positions:
        print("\n  No positions found (or whales have no qualifying positions).")
        return

    print(f"\n  Found {len(positions)} positions from top whales:\n")
    print(f"  {'Title':<45}  {'Outcome':>8}  {'Size':>10}  {'Trader':<15}")
    print(f"  {'─' * 45}  {'─' * 8}  {'─' * 10}  {'─' * 15}")
    for p in positions[:15]:
        print(f"  {p['title']:<45}  {p['outcome']:>8}  {p['size']:>10.1f}  {p['trader']:<15}")

    print()
    placed = place_copy_orders(
        positions,
        scale=args.scale,
        max_per_order=args.max_per_order,
        dry_run=args.dry_run,
    )

    if args.dry_run:
        print(f"\n  Would copy {len(positions)} positions. Use without --dry-run to place orders.")
    else:
        print(f"\n  Placed {placed} orders.")


if __name__ == "__main__":
    main()
