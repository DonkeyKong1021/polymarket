"""
Example 3 – Trader Leaderboard
================================
The Data API has a public leaderboard showing top traders ranked by
PnL (profit & loss) or trading volume.

Endpoint:
  GET https://data-api.polymarket.com/v1/leaderboard

Key params:
  category    – OVERALL, POLITICS, SPORTS, CRYPTO, CULTURE, WEATHER,
                ECONOMICS, TECH, FINANCE, MENTIONS
  timePeriod  – DAY, WEEK, MONTH, ALL
  orderBy     – PNL or VOL
  limit       – max 50
  offset      – for pagination
  user        – filter to a single wallet address
  userName    – filter to a single username

Each entry includes:
  • rank, userName, pnl, vol
  • profileImage, xUsername, verifiedBadge
  • proxyWallet (their trading wallet address — useful for
    looking up their positions/trades in other endpoints)

Run:
    python 03_leaderboard.py
    python 03_leaderboard.py --category CRYPTO --period WEEK
    python 03_leaderboard.py --order-by VOL --period ALL
"""

import argparse
import httpx

DATA_URL = "https://data-api.polymarket.com"

CATEGORIES = ["OVERALL", "POLITICS", "SPORTS", "CRYPTO", "CULTURE",
              "MENTIONS", "WEATHER", "ECONOMICS", "TECH", "FINANCE"]
PERIODS = ["DAY", "WEEK", "MONTH", "ALL"]


def fetch_leaderboard(
    category: str = "OVERALL",
    time_period: str = "DAY",
    order_by: str = "PNL",
    limit: int = 25,
    offset: int = 0,
) -> list[dict]:
    """Fetch the trader leaderboard."""
    params = {
        "category": category,
        "timePeriod": time_period,
        "orderBy": order_by,
        "limit": limit,
        "offset": offset,
    }
    with httpx.Client(timeout=30.0) as client:
        resp = client.get(f"{DATA_URL}/v1/leaderboard", params=params)
        resp.raise_for_status()
        return resp.json()


def main():
    parser = argparse.ArgumentParser(description="Polymarket trader leaderboard")
    parser.add_argument("--category", type=str, default="OVERALL",
                        choices=CATEGORIES, help="Market category")
    parser.add_argument("--period", type=str, default="DAY",
                        choices=PERIODS, help="Time period")
    parser.add_argument("--order-by", type=str, default="PNL",
                        choices=["PNL", "VOL"], help="Sort by PnL or Volume")
    parser.add_argument("--limit", type=int, default=25)
    args = parser.parse_args()

    print("=" * 80)
    print(f"Trader Leaderboard — {args.category} / {args.period} / by {args.order_by}")
    print("=" * 80)

    entries = fetch_leaderboard(
        category=args.category,
        time_period=args.period,
        order_by=args.order_by,
        limit=args.limit,
    )
    print(f"\nGot {len(entries)} entries.\n")

    if not entries:
        print("  No leaderboard data found for these filters.")
        return

    # Table
    sort_label = "PnL" if args.order_by == "PNL" else "Volume"
    print(f"  {'Rank':>4}  {'Trader':<25}  {sort_label:>14}  {'Volume':>14}  {'PnL':>14}  {'Verified':>8}")
    print(f"  {'─' * 4}  {'─' * 25}  {'─' * 14}  {'─' * 14}  {'─' * 14}  {'─' * 8}")

    for entry in entries:
        rank = entry.get("rank", "?")
        name = entry.get("userName") or entry.get("proxyWallet", "?")[:14] + "..."
        pnl = entry.get("pnl", 0)
        vol = entry.get("vol", 0)
        verified = "✓" if entry.get("verifiedBadge") else ""
        x_user = entry.get("xUsername", "")

        display_name = name[:25]
        if x_user:
            display_name = f"{name[:18]} @{x_user[:6]}" if len(name) > 18 else f"{name} @{x_user[:6]}"
            display_name = display_name[:25]

        pnl_str = f"${pnl:>+13,.2f}" if pnl else "           $0"
        vol_str = f"${vol:>13,.2f}" if vol else "           $0"

        print(f"  {rank:>4}  {display_name:<25}  {pnl_str}  {vol_str}  {pnl_str}  {verified:>8}")

    # Show top trader's wallet for use with other endpoints
    top = entries[0]
    wallet = top.get("proxyWallet", "N/A")
    print(f"""
{'─' * 80}
TIP: Use a trader's proxyWallet address with other Data API endpoints:

  Top trader wallet: {wallet}

  # Their positions:
  GET {DATA_URL}/positions?user={wallet}

  # Their trades:
  GET {DATA_URL}/trades?user={wallet}

  # Their activity:
  GET {DATA_URL}/activity?user={wallet}

Available categories: {', '.join(CATEGORIES)}
Available periods:    {', '.join(PERIODS)}
""")


if __name__ == "__main__":
    main()
