"""
Example 2 – Deep-dive into a single event
==========================================
Fetches one event and walks through every important field so you
understand the data model:

    Event
     └── markets[]          ← one event can have multiple markets
          ├── id             ← the numeric market ID
          ├── question       ← e.g. "Will BTC go up in the next 5 min?"
          ├── clobTokenIds   ← JSON array of two token IDs [outcome_yes, outcome_no]
          ├── outcomePrices  ← JSON array of two prices (yes, no) -- sums to ~$1
          ├── enableOrderBook← whether the CLOB is live for this market
          ├── volume         ← total volume traded
          ├── eventStartTime ← when the 5-min window opens
          └── endDate        ← when it closes

Two ways to fetch a single event:
  • By ID   → GET /events/<id>
  • By slug → GET /events/slug/<slug>

Run:
    python 02_event_deep_dive.py
    python 02_event_deep_dive.py --slug "will-btc-go-up-..."
"""

import argparse
import json
import httpx

BASE_URL = "https://gamma-api.polymarket.com"


def fetch_event_by_id(event_id: int) -> dict:
    url = f"{BASE_URL}/events/{event_id}"
    with httpx.Client(timeout=30.0) as client:
        resp = client.get(url)
        resp.raise_for_status()
        return resp.json()


def fetch_event_by_slug(slug: str) -> dict:
    url = f"{BASE_URL}/events/slug/{slug}"
    with httpx.Client(timeout=30.0) as client:
        resp = client.get(url)
        resp.raise_for_status()
        return resp.json()


def fetch_latest_event() -> dict:
    """Helper: grab a current, active event to inspect.

    NOTE: The Gamma API returns events in ascending ID order by default,
    so without active/closed filters you'd get ancient events from 2021.
    We filter to active=true & closed=false to get something current.
    """
    url = f"{BASE_URL}/events"
    params = {"limit": 1, "active": "true", "closed": "false"}
    with httpx.Client(timeout=30.0) as client:
        resp = client.get(url, params=params)
        resp.raise_for_status()
        data = resp.json()
    if not data:
        raise SystemExit("No events found!")
    return data[0]


def inspect_event(event: dict):
    """Pretty-print the important parts of an event."""
    print("=" * 60)
    print(f"Event: {event.get('title')}")
    print("=" * 60)

    # Top-level fields
    for key in ["id", "slug", "title", "active", "closed", "startDate",
                 "endDate", "seriesSlug", "description"]:
        print(f"  {key:18s}: {event.get(key)}")

    # Tags
    tags = event.get("tags") or []
    if tags:
        print(f"\n  Tags ({len(tags)}):")
        for t in tags:
            print(f"    • id={t.get('id')}  slug={t.get('slug')}  label={t.get('label')}")

    # Markets
    markets = event.get("markets") or []
    print(f"\n  Markets ({len(markets)}):")
    for j, m in enumerate(markets):
        print(f"\n  ── Market {j} ──")
        print(f"    id              : {m.get('id')}")
        print(f"    question        : {m.get('question')}")
        print(f"    enableOrderBook : {m.get('enableOrderBook')}")
        print(f"    active          : {m.get('active')}")
        print(f"    closed          : {m.get('closed')}")
        print(f"    volume          : {m.get('volume')}")
        print(f"    eventStartTime  : {m.get('eventStartTime')}")
        print(f"    endDate         : {m.get('endDate')}")

        # Token IDs – these are what you pass to the CLOB to trade
        raw_tokens = m.get("clobTokenIds", "[]")
        tokens = json.loads(raw_tokens) if isinstance(raw_tokens, str) else raw_tokens
        print(f"    clobTokenIds    : {tokens}")
        if len(tokens) == 2:
            print(f"      ↳ outcome YES : {tokens[0]}")
            print(f"      ↳ outcome NO  : {tokens[1]}")

        # Prices
        raw_prices = m.get("outcomePrices", "[]")
        prices = json.loads(raw_prices) if isinstance(raw_prices, str) else raw_prices
        print(f"    outcomePrices   : {prices}")
        if len(prices) == 2:
            print(f"      ↳ YES price   : ${float(prices[0]):.4f}")
            print(f"      ↳ NO  price   : ${float(prices[1]):.4f}")

    # Dump raw JSON at the end for reference
    print("\n" + "=" * 60)
    print("Full raw JSON:")
    print("=" * 60)
    print(json.dumps(event, indent=2))


def main():
    parser = argparse.ArgumentParser(description="Inspect a single Gamma event")
    parser.add_argument("--id", type=int, help="Fetch event by numeric ID")
    parser.add_argument("--slug", type=str, help="Fetch event by slug")
    args = parser.parse_args()

    if args.id:
        event = fetch_event_by_id(args.id)
    elif args.slug:
        event = fetch_event_by_slug(args.slug)
    else:
        print("No --id or --slug given, fetching the latest event...\n")
        event = fetch_latest_event()

    inspect_event(event)


if __name__ == "__main__":
    main()
