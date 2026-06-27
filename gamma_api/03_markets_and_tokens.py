"""
Example 3 – Markets & Tokens
=============================
Events contain markets, and markets contain tokens.  This example
focuses on the /markets endpoint and explains the relationship:

    ┌─────────────────────────────────────────────────────┐
    │  Event  (human story, e.g. "BTC 5-min up or down")  │
    │    └── Market  (tradeable question)                  │
    │          ├── Token YES (clobTokenIds[0])             │
    │          └── Token NO  (clobTokenIds[1])             │
    └─────────────────────────────────────────────────────┘

Tokens are what you actually *trade* on the CLOB.  Each token is a
binary outcome share priced 0-$1.  YES + NO prices ≈ $1.

The /markets endpoint lets you query markets directly (without going
through events first).

Run:
    python 03_markets_and_tokens.py
    python 03_markets_and_tokens.py --market-id 12345
"""

import argparse
import json
import httpx

BASE_URL = "https://gamma-api.polymarket.com"


def list_markets(limit: int = 5, active: bool = True, closed: bool = False) -> list[dict]:
    """Fetch current, active markets.

    NOTE: The Gamma API returns results in ascending ID order by default,
    so without filters you'd get ancient markets from 2021.
    We default to active=True & closed=False to get live markets.
    """
    url = f"{BASE_URL}/markets"
    params = {
        "limit": limit,
        "active": str(active).lower(),
        "closed": str(closed).lower(),
    }
    with httpx.Client(timeout=30.0) as client:
        resp = client.get(url, params=params)
        resp.raise_for_status()
        return resp.json()


def fetch_market(market_id: int) -> dict:
    """Fetch a single market by ID."""
    url = f"{BASE_URL}/markets/{market_id}"
    with httpx.Client(timeout=30.0) as client:
        resp = client.get(url)
        resp.raise_for_status()
        return resp.json()


def show_market_summary(m: dict, index: int | None = None):
    """Print a clear summary of one market."""
    header = f"Market {index}" if index is not None else "Market"
    print(f"\n── {header} ──")
    print(f"  id              : {m.get('id')}")
    print(f"  question        : {m.get('question')}")
    print(f"  conditionId     : {m.get('conditionId')}")
    print(f"  enableOrderBook : {m.get('enableOrderBook')}")
    print(f"  active / closed : {m.get('active')} / {m.get('closed')}")
    print(f"  volume          : {m.get('volume')}")
    print(f"  liquidity       : {m.get('liquidity')}")

    # Tokens
    raw_tokens = m.get("clobTokenIds", "[]")
    tokens = json.loads(raw_tokens) if isinstance(raw_tokens, str) else raw_tokens

    raw_prices = m.get("outcomePrices", "[]")
    prices = json.loads(raw_prices) if isinstance(raw_prices, str) else raw_prices

    outcomes = m.get("outcomes", "[]")
    if isinstance(outcomes, str):
        outcomes = json.loads(outcomes)

    print(f"  outcomes        : {outcomes}")
    print(f"  tokens & prices :")
    for k, token_id in enumerate(tokens):
        label = outcomes[k] if k < len(outcomes) else f"outcome_{k}"
        price = f"${float(prices[k]):.4f}" if k < len(prices) else "?"
        print(f"    [{k}] {label:6s}  token={token_id}  price={price}")

    # Reward info (some markets have maker/taker rewards)
    rewards = m.get("rewards", {})
    if rewards:
        print(f"  rewards:")
        for rk, rv in rewards.items():
            print(f"    {rk}: {rv}")


def main():
    parser = argparse.ArgumentParser(description="Explore Gamma markets & tokens")
    parser.add_argument("--market-id", type=int, help="Fetch a specific market by ID")
    parser.add_argument("--limit", type=int, default=5, help="Number of markets to list")
    args = parser.parse_args()

    if args.market_id:
        print("=" * 60)
        print(f"Fetching market {args.market_id}...")
        print("=" * 60)
        m = fetch_market(args.market_id)
        show_market_summary(m)
        print("\n\nRaw JSON:")
        print(json.dumps(m, indent=2))
    else:
        print("=" * 60)
        print(f"Listing {args.limit} recent markets")
        print("=" * 60)
        markets = list_markets(limit=args.limit)
        print(f"Got {len(markets)} markets.\n")
        for i, m in enumerate(markets, 1):
            show_market_summary(m, index=i)

        # Explain the relationship
        print("\n" + "=" * 60)
        print("KEY TAKEAWAY")
        print("=" * 60)
        print("""
  Event  →  contains 1+ Markets  →  each Market has 2 Tokens (YES/NO)

  To TRADE, you need:
    1. The token ID  (from clobTokenIds)
    2. The side      (YES = clobTokenIds[0], NO = clobTokenIds[1])
    3. A price       ($0.01 – $0.99)
    4. A size        (number of shares)

  You send these to the CLOB (order book) API, NOT the Gamma API.
  Gamma is read-only for discovery; the CLOB is for trading.
""")


if __name__ == "__main__":
    main()
