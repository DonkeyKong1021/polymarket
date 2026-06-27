"""
Example 1 – List events from the Gamma API
============================================
The simplest possible call: hit /events and print what comes back.

The Gamma API is Polymarket's *public* discovery layer.  It returns
human-readable event data (titles, slugs, dates) along with the
market/token IDs you need to trade on the CLOB.

Base URL:  https://gamma-api.polymarket.com

Key endpoints we'll explore in these examples:
  GET /events          – list events (with filters)
  GET /events/:id      – single event by numeric ID
  GET /events/slug/:s  – single event by slug
  GET /markets         – list markets directly
  GET /markets/:id     – single market

Run:
    python 01_list_events.py
"""

import json
import httpx

BASE_URL = "https://gamma-api.polymarket.com"


def list_events(limit: int = 5, active: bool = True, closed: bool = False) -> list[dict]:
    """Fetch current events.

    NOTE: The Gamma API returns events in ascending ID order by default,
    so without filters you'd get the oldest events (from 2021!).
    We default to active=True & closed=False to get live, current events.
    """
    url = f"{BASE_URL}/events"
    params = {
        "limit": limit,
        "active": str(active).lower(),
        "closed": str(closed).lower(),
    }

    with httpx.Client(timeout=30.0) as client:
        resp = client.get(url, params=params)
        resp.raise_for_status()
        return resp.json()


def main():
    print("=" * 60)
    print("Gamma API – List Events")
    print("=" * 60)

    events = list_events(limit=5)
    print(f"\nFetched {len(events)} events.\n")

    for i, ev in enumerate(events, 1):
        print(f"── Event {i} ──")
        print(f"  ID        : {ev.get('id')}")
        print(f"  Title     : {ev.get('title')}")
        print(f"  Slug      : {ev.get('slug')}")
        print(f"  Active    : {ev.get('active')}")
        print(f"  Closed    : {ev.get('closed')}")
        print(f"  Start     : {ev.get('startDate')}")
        print(f"  End       : {ev.get('endDate')}")
        print(f"  # Markets : {len(ev.get('markets', []))}")
        print()

    # Dump the raw JSON of the first event so you can see the full shape
    if events:
        print("=" * 60)
        print("Raw JSON for the first event (so you can see every field):")
        print("=" * 60)
        print(json.dumps(events[0], indent=2))


if __name__ == "__main__":
    main()
