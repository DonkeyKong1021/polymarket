"""
Example 2 – Midpoint, Price & Spread
=====================================
Three CLOB endpoints for reading prices (all public, no auth):

  GET /midpoint?token_id=...
    → Returns { "mid": "0.55" }
    → The midpoint between best bid and best ask.

  GET /price?token_id=...&side=BUY
  GET /price?token_id=...&side=SELL
    → Returns { "price": "0.56" }
    → The effective price you'd get for a market BUY or SELL.
    → BUY price ≥ midpoint (you cross the spread upward)
    → SELL price ≤ midpoint (you cross the spread downward)

  GET /book?token_id=...
    → From the book we derive: best_bid, best_ask, spread

This example fetches all three for BOTH tokens in a market (YES and NO)
so you can see how they relate.

Key insight:
  YES price + NO price ≈ $1.00  (always, because one must win)

Run:
    python 02_midpoint_and_price.py
    python 02_midpoint_and_price.py --yes-token <id> --no-token <id>
"""

import argparse
import json
import httpx

CLOB_URL = "https://clob.polymarket.com"
GAMMA_URL = "https://gamma-api.polymarket.com"


def fetch_live_tokens() -> tuple[str, str, str]:
    """Auto-fetch YES and NO token IDs from a live Gamma market.

    Validates against the CLOB /book endpoint to avoid 404s.
    Returns (yes_token, no_token, description).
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
                if len(tokens) != 2:
                    continue
                # Validate YES token against CLOB
                try:
                    check = client.get(f"{CLOB_URL}/book", params={"token_id": tokens[0]})
                    if check.status_code == 200:
                        label = m.get("question", ev.get("title", "unknown"))
                        return tokens[0], tokens[1], label
                except Exception:
                    continue

    raise SystemExit("No active market with a live CLOB order book found!")


def fetch_midpoint(token_id: str) -> float | None:
    """GET /midpoint → midpoint price between best bid and best ask."""
    with httpx.Client(timeout=15.0) as client:
        resp = client.get(f"{CLOB_URL}/midpoint", params={"token_id": token_id})
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        data = resp.json()
    mid = data.get("mid")
    return float(mid) if mid is not None else None


def fetch_price(token_id: str, side: str) -> float | None:
    """GET /price → effective price for a BUY or SELL.

    side must be "BUY" or "SELL" (case-insensitive in practice).
    """
    with httpx.Client(timeout=15.0) as client:
        resp = client.get(f"{CLOB_URL}/price", params={
            "token_id": token_id, "side": side.upper(),
        })
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        data = resp.json()
    price = data.get("price")
    return float(price) if price is not None else None


def fetch_best_bid_ask(token_id: str) -> tuple[float | None, float | None]:
    """Derive best bid & ask from the order book."""
    with httpx.Client(timeout=15.0) as client:
        resp = client.get(f"{CLOB_URL}/book", params={"token_id": token_id})
        if resp.status_code == 404:
            return None, None
        resp.raise_for_status()
        data = resp.json()

    bids = data.get("bids") or []
    asks = data.get("asks") or []
    best_bid = float(bids[0]["price"]) if bids else None
    best_ask = float(asks[0]["price"]) if asks else None
    return best_bid, best_ask


def show_token_prices(token_id: str, label: str):
    """Fetch and display all price info for one token."""
    mid = fetch_midpoint(token_id)
    buy_price = fetch_price(token_id, "BUY")
    sell_price = fetch_price(token_id, "SELL")
    best_bid, best_ask = fetch_best_bid_ask(token_id)

    spread = (best_ask - best_bid) if (best_ask and best_bid) else None

    print(f"\n  ── {label} ──")
    print(f"  Token: {token_id[:40]}...")
    print(f"  Midpoint    : {f'${mid:.4f}' if mid else 'N/A'}")
    print(f"  BUY  price  : {f'${buy_price:.4f}' if buy_price else 'N/A'}  (what you pay to buy)")
    print(f"  SELL price  : {f'${sell_price:.4f}' if sell_price else 'N/A'}  (what you get when selling)")
    print(f"  Best bid    : {f'${best_bid:.4f}' if best_bid else 'N/A'}  (highest someone will pay)")
    print(f"  Best ask    : {f'${best_ask:.4f}' if best_ask else 'N/A'}  (lowest someone will sell)")
    print(f"  Spread      : {f'${spread:.4f}' if spread else 'N/A'}")

    return mid


def main():
    parser = argparse.ArgumentParser(description="CLOB midpoint, price & spread")
    parser.add_argument("--yes-token", type=str, help="YES token ID")
    parser.add_argument("--no-token", type=str, help="NO token ID")
    args = parser.parse_args()

    if args.yes_token and args.no_token:
        yes_token, no_token = args.yes_token, args.no_token
        label = "(user-provided tokens)"
    else:
        print("No tokens given, auto-fetching from Gamma...\n")
        yes_token, no_token, label = fetch_live_tokens()

    print("=" * 60)
    print(f"Market: {label}")
    print("=" * 60)

    mid_yes = show_token_prices(yes_token, "YES token")
    mid_no = show_token_prices(no_token, "NO token")

    # Show how YES + NO ≈ $1.00
    print("\n" + "=" * 60)
    print("KEY INSIGHT: YES + NO ≈ $1.00")
    print("=" * 60)
    if mid_yes is not None and mid_no is not None:
        total = mid_yes + mid_no
        print(f"  YES mid: ${mid_yes:.4f}")
        print(f"  NO  mid: ${mid_no:.4f}")
        print(f"  Total  : ${total:.4f}  {'✓ close to $1' if abs(total - 1.0) < 0.05 else '⚠ drift detected'}")
    else:
        print("  (Could not compute — one or both midpoints unavailable)")

    print(f"""
EXPLANATION:
  /midpoint   → average of best bid & best ask (the "fair" price)
  /price?side → effective execution price if you hit the book now
                BUY  price ≥ midpoint (you pay the ask side)
                SELL price ≤ midpoint (you receive the bid side)

  YES + NO ≈ $1 because exactly one outcome wins and pays $1.
  If they don't sum to $1, there's an arbitrage opportunity.
""")


if __name__ == "__main__":
    main()
