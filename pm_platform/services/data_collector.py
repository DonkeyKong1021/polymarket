"""Data collection service - fetches from APIs and writes to DB."""
import json
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pm_platform.db import SessionLocal
from pm_platform.db.models import BacktestEvent, BacktestResolution


def _get_price_at_binance(asset: str, timestamp_iso: str) -> float | None:
    import httpx
    syms = {"BTC": "BTCUSDT", "ETH": "ETHUSDT", "XRP": "XRPUSDT"}
    symbol = syms.get(asset.upper(), "BTCUSDT")
    try:
        s = timestamp_iso.replace("Z", "+00:00").strip()
        dt = datetime.fromisoformat(s)
        ts_ms = int(dt.timestamp() * 1000)
    except Exception:
        return None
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


def resolve_outcome(price_start: float | None, price_end: float | None) -> str | None:
    if price_start is None or price_end is None:
        return None
    return "Up" if price_end >= price_start else "Down"


def collect_and_resolve(assets: list[str], limit: int = 50) -> dict:
    """Fetch closed events, resolve, store in DB."""
    from bots.polyclient.gamma import fetch_events

    TAG_5M = 102892
    events_raw = fetch_events(tag_id=TAG_5M, closed=True, active=False, limit=limit)
    series = {"BTC": "btc-up-or-down-5m", "ETH": "eth-up-or-down-5m", "XRP": "xrp-up-or-down-5m"}
    events = []
    for ev in events_raw:
        slug = ev.get("seriesSlug", "")
        if slug not in series.values():
            continue
        asset = next((a for a, s in series.items() if s == slug), "BTC")
        if asset not in assets:
            continue
        markets = ev.get("markets") or []
        if not markets:
            continue
        m = markets[0]
        raw = m.get("clobTokenIds", "[]")
        tokens = json.loads(raw) if isinstance(raw, str) else raw
        if len(tokens) != 2:
            continue
        ws = m.get("eventStartTime") or ev.get("startTime") or ""
        we = m.get("endDate") or ev.get("endDate") or ""
        if not ws or not we:
            continue
        events.append({
            "slug": ev.get("slug", ""),
            "asset": asset,
            "up_token_id": tokens[0],
            "down_token_id": tokens[1],
            "window_start_utc": ws,
            "window_end_utc": we,
        })

    db = SessionLocal()
    try:
        existing_slugs = {r[0] for r in db.query(BacktestEvent.slug).all()}
        added = 0
        for ev in events:
            if ev["slug"] not in existing_slugs:
                db.add(BacktestEvent(
                    slug=ev["slug"],
                    asset=ev["asset"],
                    up_token_id=ev["up_token_id"],
                    down_token_id=ev["down_token_id"],
                    window_start_utc=ev["window_start_utc"],
                    window_end_utc=ev["window_end_utc"],
                ))
                existing_slugs.add(ev["slug"])
                added += 1
        db.commit()

        resolutions = []
        for ev in events:
            price_start = _get_price_at_binance(ev["asset"], ev["window_start_utc"])
            price_end = _get_price_at_binance(ev["asset"], ev["window_end_utc"])
            outcome = resolve_outcome(price_start, price_end)
            if outcome:
                existing = db.query(BacktestResolution).filter_by(slug=ev["slug"]).first()
                if existing:
                    existing.outcome = outcome
                    existing.price_start = price_start
                    existing.price_end = price_end
                else:
                    db.add(BacktestResolution(
                        slug=ev["slug"],
                        asset=ev["asset"],
                        outcome=outcome,
                        price_start=price_start,
                        price_end=price_end,
                        window_start_utc=ev["window_start_utc"],
                        window_end_utc=ev["window_end_utc"],
                        up_token_id=ev["up_token_id"],
                        down_token_id=ev["down_token_id"],
                    ))
                resolutions.append(ev["slug"])
            if len(events) > 10 and (ev == events[len(events) // 2]):
                time.sleep(0.5)
        db.commit()

        return {
            "events_added": added,
            "events_total": db.query(BacktestEvent).count(),
            "resolutions": len(resolutions),
            "resolutions_total": db.query(BacktestResolution).count(),
        }
    finally:
        db.close()
