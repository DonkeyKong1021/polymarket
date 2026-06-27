"""
Example 4 – Search & Filter
============================
The Gamma /events endpoint supports several query parameters for
filtering.  This example demonstrates the most useful ones.

Common query params for GET /events:
  ┌──────────────┬────────────────────────────────────────────────┐
  │ Param        │ Description                                    │
  ├──────────────┼────────────────────────────────────────────────┤
  │ limit        │ Max results (default varies, max ~100)         │
  │ offset       │ Pagination offset                              │
  │ closed       │ "true" or "false" – filter by closed status    │
  │ active       │ "true" or "false" – filter by active status    │
  │ tag_id       │ Numeric tag ID to filter by category           │
  │ slug         │ Filter events by slug pattern                  │
  │ id           │ Fetch specific event by ID                     │
  └──────────────┴────────────────────────────────────────────────┘

Useful tag IDs (discovered by inspecting events):
  • 102892  = "5M"  (5-minute crypto events)

Series slugs for 5-min crypto:
  • btc-up-or-down-5m
  • eth-up-or-down-5m
  • xrp-up-or-down-5m

Run:
    python 04_search_and_filter.py
    python 04_search_and_filter.py --tag 102892
    python 04_search_and_filter.py --closed
"""

import argparse
import json
import httpx

BASE_URL = "https://gamma-api.polymarket.com"


def search_events(
    tag_id: int | None = None,
    closed: bool = False,
    active: bool | None = None,
    limit: int = 10,
    offset: int = 0,
) -> list[dict]:
    """Search events with filters."""
    url = f"{BASE_URL}/events"
    params: dict = {"limit": limit, "offset": offset}
    if tag_id is not None:
        params["tag_id"] = tag_id
    if closed:
        params["closed"] = "true"
    if active is not None:
        params["active"] = str(active).lower()

    with httpx.Client(timeout=30.0) as client:
        resp = client.get(url, params=params)
        resp.raise_for_status()
        return resp.json()


def show_event_row(ev: dict, index: int):
    """One-line summary of an event."""
    markets = ev.get("markets") or []
    series = ev.get("seriesSlug", "—")
    status = "CLOSED" if ev.get("closed") else ("ACTIVE" if ev.get("active") else "INACTIVE")
    print(f"  {index:3d}. [{status:8s}] {ev.get('title', '?')[:60]:60s}  series={series}  markets={len(markets)}")


def main():
    parser = argparse.ArgumentParser(description="Search & filter Gamma events")
    parser.add_argument("--tag", type=int, help="Filter by tag_id (e.g. 102892 for 5M)")
    parser.add_argument("--closed", action="store_true", help="Show closed events")
    parser.add_argument("--active", action="store_true", help="Show only active events")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--offset", type=int, default=0)
    args = parser.parse_args()

    print("=" * 60)
    print("Gamma API – Search & Filter Events")
    print("=" * 60)
    print(f"  Filters: tag_id={args.tag}  closed={args.closed}  active={args.active or 'any'}")
    print(f"  Pagination: limit={args.limit}  offset={args.offset}")
    print()

    events = search_events(
        tag_id=args.tag,
        closed=args.closed,
        active=True if args.active else None,
        limit=args.limit,
        offset=args.offset,
    )
    print(f"Got {len(events)} events:\n")

    for i, ev in enumerate(events, 1):
        show_event_row(ev, i)

    # Group by series slug to show what categories are available
    series_map: dict[str, int] = {}
    for ev in events:
        s = ev.get("seriesSlug") or "(none)"
        series_map[s] = series_map.get(s, 0) + 1

    print(f"\n{'─' * 60}")
    print("Series breakdown:")
    for slug, count in sorted(series_map.items(), key=lambda x: -x[1]):
        print(f"  {slug:40s} → {count} events")

    # Tip about 5M events
    print(f"\n{'─' * 60}")
    print("TIP: To find 5-minute crypto events specifically, use:")
    print("    python 04_search_and_filter.py --tag 102892")
    print()
    print("This uses tag_id 102892 which corresponds to the '5M' tag.")
    print("The results will include BTC, ETH, and XRP 5-minute events.")
    print("You can identify the asset from the seriesSlug field:")
    print("    btc-up-or-down-5m  →  BTC")
    print("    eth-up-or-down-5m  →  ETH")
    print("    xrp-up-or-down-5m  →  XRP")


if __name__ == "__main__":
    main()
