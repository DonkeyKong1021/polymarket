#!/usr/bin/env python3
"""
Crypto Price vs Market Discrepancy Bot
=======================================
5-min markets resolve from crypto price. This bot alerts when the market's
implied probability (YES midpoint) diverges from a "true" probability
derived from live price vs window-start price.

APIs: RTDS WebSocket (live crypto), CLOB (midpoint), Gamma (5-min events).

Run:
    python -m bots.crypto_discrepancy.run
    python -m bots.crypto_discrepancy.run --threshold 0.15
    python -m bots.crypto_discrepancy.run --asset BTC --count 20
"""

import argparse
import asyncio
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import websockets

RTDS_WS = "wss://ws-live-data.polymarket.com"
TAG_5M = 102892  # Gamma tag for 5-minute events

# Binance symbol mapping for RTDS
SYMBOL_MAP = {"BTC": "btcusdt", "ETH": "ethusdt", "SOL": "solusdt", "XRP": "xrpusdt"}


def _true_prob_from_prices(price_start: float, price_current: float) -> float:
    """Estimate P(Up) from price move. Linear mapping."""
    if price_start <= 0:
        return 0.5
    pct = (price_current - price_start) / price_start
    # Map -2% -> 0.3, 0% -> 0.5, +2% -> 0.7 (clamped)
    prob = 0.5 + 10.0 * pct  # sensitivity
    return max(0.2, min(0.8, prob))


# Series slug for Gamma 5-min events
SERIES_SLUGS = {"BTC": "btc-up-or-down-5m", "ETH": "eth-up-or-down-5m",
                "XRP": "xrp-up-or-down-5m", "SOL": "sol-up-or-down-5m"}


def _get_price_at_simple(asset: str, timestamp_iso: str) -> float | None:
    """Simple price-at-time via Binance klines (no 5_min_crypto dep)."""
    from datetime import datetime
    try:
        s = timestamp_iso.replace("Z", "+00:00").strip()
        dt = datetime.fromisoformat(s)
        ts_ms = int(dt.timestamp() * 1000)
    except Exception:
        return None
    syms = {"BTC": "BTCUSDT", "ETH": "ETHUSDT", "XRP": "XRPUSDT"}
    symbol = syms.get(asset.upper(), "BTCUSDT")
    import httpx
    start_ms = (ts_ms // 60_000) * 60_000
    try:
        with httpx.Client(timeout=15.0) as client:
            r = client.get(
                "https://api.binance.us/api/v3/klines",
                params={"symbol": symbol, "interval": "1m", "startTime": start_ms, "limit": 1},
            )
            r.raise_for_status()
            data = r.json()
        if data and isinstance(data, list) and data[0]:
            return float(data[0][1])
    except Exception:
        pass
    return None


async def rtds_price_stream(asset: str, latest: dict):
    """Subscribe to RTDS and update latest price."""
    symbol = SYMBOL_MAP.get(asset.upper(), "btcusdt")
    msg = json.dumps({
        "action": "subscribe",
        "subscriptions": [{"topic": "crypto_prices", "type": "update", "filters": symbol}],
    })
    try:
        async with websockets.connect(RTDS_WS) as ws:
            await ws.send(msg)
            async def ping_loop():
                while True:
                    await asyncio.sleep(5)
                    await ws.ping()
            ping_task = asyncio.create_task(ping_loop())
            try:
                async for raw in ws:
                    if not raw or not raw.strip():
                        continue
                    try:
                        data = json.loads(raw)
                    except json.JSONDecodeError:
                        continue
                    payload = data.get("payload") or {}
                    if payload.get("symbol") == symbol:
                        latest["price"] = payload.get("value")
                        latest["ts"] = payload.get("timestamp")
            finally:
                ping_task.cancel()
    except Exception as e:
        latest["error"] = str(e)


async def check_loop(
    asset: str,
    latest: dict,
    threshold: float,
    max_count: int,
):
    """Periodically fetch 5-min event, compare implied vs true prob."""
    from bots.polyclient.gamma import fetch_events
    from bots.polyclient.clob import fetch_midpoint

    print("=" * 70)
    print("Crypto Price vs Market Discrepancy")
    print(f"Asset: {asset} | Alert when |implied - true| > {threshold}")
    print("=" * 70)
    print("\n  Waiting for RTDS price feed and active 5-min event...\n")

    count = 0
    while True:
        await asyncio.sleep(5)
        if latest.get("error"):
            print(f"  RTDS error: {latest['error']}")
            continue
        price_current = latest.get("price")
        if price_current is None:
            continue

        events = fetch_events(tag_id=TAG_5M, closed=False, limit=20)
        for ev in events:
            if ev.get("seriesSlug", "") != SERIES_SLUGS.get(asset, "btc-up-or-down-5m"):
                continue
            markets = ev.get("markets") or []
            if not markets:
                continue
            m = markets[0]
            raw = m.get("clobTokenIds", "[]")
            tokens = json.loads(raw) if isinstance(raw, str) else raw
            if not tokens:
                continue
            window_start = m.get("eventStartTime") or m.get("startTime") or ev.get("startTime")
            if not window_start:
                continue

            # Implied prob = YES midpoint
            mid = fetch_midpoint(tokens[0])
            if mid is None:
                continue
            implied = mid

            # True prob from price at start vs current
            price_start = _get_price_at_simple(asset, window_start)
            if price_start is None:
                continue
            true_prob = _true_prob_from_prices(price_start, price_current)
            divergence = abs(implied - true_prob)

            label = (m.get("question") or ev.get("title", "?"))[:50]
            print(f"  {label}")
            print(f"    Implied: {implied:.3f} | True(est): {true_prob:.3f} | Δ={divergence:.3f}")

            if divergence >= threshold:
                print(f"\n  *** DISCREPANCY ALERT *** Δ >= {threshold}")
                print(f"    Market says {implied:.1%} Up, price suggests ~{true_prob:.1%}")
                print()

            count += 1
            if max_count > 0 and count >= max_count:
                return
            break  # one event per cycle
        else:
            pass  # no matching event


def main():
    parser = argparse.ArgumentParser(description="Crypto Price vs Market Discrepancy")
    parser.add_argument("--asset", default="BTC", choices=["BTC", "ETH", "XRP", "SOL"])
    parser.add_argument("--threshold", type=float, default=0.1,
                        help="Alert when |implied - true| >= this")
    parser.add_argument("--count", type=int, default=0,
                        help="Stop after N checks (0 = infinite)")
    args = parser.parse_args()

    async def run_all():
        latest = {}
        rtds_task = asyncio.create_task(rtds_price_stream(args.asset, latest))
        try:
            await asyncio.sleep(3)  # let RTDS receive first price
            await check_loop(args.asset, latest, args.threshold, args.count)
        finally:
            rtds_task.cancel()
            try:
                await rtds_task
            except asyncio.CancelledError:
                pass

    try:
        asyncio.run(run_all())
    except KeyboardInterrupt:
        print("\n  Stopped.")


if __name__ == "__main__":
    main()
