"""
Example 2 – Price History
==========================
Fetch historical price data for a token and display it as an ASCII
chart.  This is the data that powers the price charts on polymarket.com.

Endpoint (on the CLOB, not Data API, but used for data analysis):
  GET https://clob.polymarket.com/prices-history

Key params:
  market    – CLOB token ID (required)
  interval  – time window: "1h", "6h", "1d", "1w", "1m", "max"
              (mutually exclusive with startTs/endTs)
  startTs   – Unix timestamp for custom start
  endTs     – Unix timestamp for custom end
  fidelity  – resolution in minutes (e.g. 60 = hourly candles)

Returns:
  { "history": [ {"t": 1697875200, "p": 0.55}, ... ] }

Run:
    python 02_price_history.py
    python 02_price_history.py --interval 1w
    python 02_price_history.py --interval 1d --fidelity 5
    python 02_price_history.py --token-id <id> --interval max
"""

import argparse
import json
from datetime import datetime, timezone

import httpx

CLOB_URL = "https://clob.polymarket.com"
GAMMA_URL = "https://gamma-api.polymarket.com"


def fetch_live_token() -> tuple[str, str]:
    """Auto-fetch a YES token from a live market with an active CLOB book."""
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
                # Validate: price history needs a token with actual trades
                try:
                    check = client.get(f"{CLOB_URL}/prices-history", params={
                        "market": tokens[0], "interval": "1d", "fidelity": 60,
                    })
                    if check.status_code == 200:
                        data = check.json()
                        history = data.get("history") or []
                        if len(history) >= 2:
                            label = m.get("question", ev.get("title", "?"))
                            return tokens[0], label
                except Exception:
                    continue

    raise SystemExit("No market with price history found!")


def fetch_price_history(
    token_id: str,
    interval: str = "1d",
    fidelity: int = 60,
    start_ts: int | None = None,
    end_ts: int | None = None,
) -> list[dict]:
    """Fetch price history from the CLOB."""
    params: dict = {"market": token_id, "fidelity": fidelity}
    if start_ts and end_ts:
        params["startTs"] = start_ts
        params["endTs"] = end_ts
    else:
        params["interval"] = interval

    with httpx.Client(timeout=30.0) as client:
        resp = client.get(f"{CLOB_URL}/prices-history", params=params)
        if resp.status_code == 404:
            return []
        resp.raise_for_status()
        data = resp.json()
    return data.get("history") or []


def ascii_chart(history: list[dict], width: int = 60, height: int = 15):
    """Render an ASCII price chart."""
    if not history:
        print("  (no data)")
        return

    prices = [h["p"] for h in history]
    times = [h["t"] for h in history]
    min_p = min(prices)
    max_p = max(prices)
    p_range = max_p - min_p if max_p != min_p else 0.01

    # Sample down to width if we have more points than columns
    if len(prices) > width:
        step = len(prices) / width
        sampled = []
        for i in range(width):
            idx = int(i * step)
            sampled.append(prices[idx])
        prices_plot = sampled
    else:
        prices_plot = prices

    # Build chart rows (top = max, bottom = min)
    for row in range(height, -1, -1):
        threshold = min_p + (row / height) * p_range
        label = f"  ${threshold:.3f} │"
        line = ""
        for p in prices_plot:
            if abs(p - threshold) < p_range / height / 2:
                line += "●"
            elif p >= threshold:
                line += "│"
            else:
                line += " "
        print(f"{label}{line}")

    # X-axis
    padding = " " * len(f"  ${min_p:.3f} │")
    print(f"{padding}{'─' * len(prices_plot)}")

    # Time labels
    if times:
        start = datetime.fromtimestamp(times[0], tz=timezone.utc).strftime("%m/%d %H:%M")
        end = datetime.fromtimestamp(times[-1], tz=timezone.utc).strftime("%m/%d %H:%M")
        gap = len(prices_plot) - len(start) - len(end)
        if gap > 0:
            print(f"{padding}{start}{' ' * gap}{end}")


def main():
    parser = argparse.ArgumentParser(description="Fetch price history")
    parser.add_argument("--token-id", type=str, help="CLOB token ID")
    parser.add_argument("--interval", type=str, default="1d",
                        help="Time window: 1h, 6h, 1d, 1w, 1m, max (default: 1d)")
    parser.add_argument("--fidelity", type=int, default=60,
                        help="Resolution in minutes (default: 60)")
    args = parser.parse_args()

    if args.token_id:
        token_id = args.token_id
        label = "(user-provided token)"
    else:
        print("No --token-id given, auto-fetching from Gamma...\n")
        token_id, label = fetch_live_token()

    print("=" * 70)
    print(f"Price History: {label}")
    print(f"Token: {token_id[:50]}...")
    print(f"Interval: {args.interval}   Fidelity: {args.fidelity} min")
    print("=" * 70)

    history = fetch_price_history(token_id, interval=args.interval, fidelity=args.fidelity)
    print(f"\nGot {len(history)} data points.\n")

    if not history:
        print("  No price history found. Try a different --interval or token.")
        return

    # ASCII chart
    ascii_chart(history)

    # Stats
    prices = [h["p"] for h in history]
    first_p = prices[0]
    last_p = prices[-1]
    high = max(prices)
    low = min(prices)
    change = last_p - first_p
    change_pct = (change / first_p * 100) if first_p else 0

    start_time = datetime.fromtimestamp(history[0]["t"], tz=timezone.utc)
    end_time = datetime.fromtimestamp(history[-1]["t"], tz=timezone.utc)

    print(f"""
{'─' * 70}
  Period     : {start_time:%Y-%m-%d %H:%M} → {end_time:%Y-%m-%d %H:%M} UTC
  Open       : ${first_p:.4f}
  Close      : ${last_p:.4f}
  High       : ${high:.4f}
  Low        : ${low:.4f}
  Change     : {'+' if change >= 0 else ''}{change:.4f} ({change_pct:+.2f}%)
  Data points: {len(history)}

ENDPOINT REFERENCE:
  GET {CLOB_URL}/prices-history
    ?market=<token_id>
    &interval=1d          # or 1h, 6h, 1w, 1m, max
    &fidelity=60          # resolution in minutes

  Note: This endpoint lives on the CLOB (not Data API) but is
  commonly used for data analysis alongside Data API endpoints.
""")


if __name__ == "__main__":
    main()
