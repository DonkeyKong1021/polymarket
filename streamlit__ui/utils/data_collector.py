"""Fetch and store backtest data from Polymarket APIs."""
import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).parent.parent / "data"
EVENTS_FILE = DATA_DIR / "backtest_events.json"
RESOLUTIONS_FILE = DATA_DIR / "backtest_resolutions.json"


def _ensure_data_dir():
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def _get_price_at_binance(asset: str, timestamp_iso: str) -> float | None:
    """Get crypto price at timestamp via Binance klines."""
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
    """Resolve Up if price_end >= price_start, else Down."""
    if price_start is None or price_end is None:
        return None
    return "Up" if price_end >= price_start else "Down"


def fetch_closed_events(assets: list[str], limit: int = 100) -> list[dict]:
    """Fetch closed 5-min events from Gamma."""
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from bots.polyclient.gamma import fetch_events

    TAG_5M = 102892
    events_raw = fetch_events(tag_id=TAG_5M, closed=True, active=False, limit=limit)
    out = []
    series = {"BTC": "btc-up-or-down-5m", "ETH": "eth-up-or-down-5m", "XRP": "xrp-up-or-down-5m"}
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
        out.append({
            "slug": ev.get("slug", ""),
            "asset": asset,
            "up_token_id": tokens[0],
            "down_token_id": tokens[1],
            "window_start_utc": ws,
            "window_end_utc": we,
        })
    return out


def collect_and_resolve(assets: list[str], limit: int = 50, progress_cb=None) -> dict:
    """
    Fetch closed events, resolve each with Binance prices, store to disk.
    progress_cb(current, total, message) for UI updates.
    """
    _ensure_data_dir()
    events = fetch_closed_events(assets=assets, limit=limit)
    if progress_cb:
        progress_cb(0, len(events), f"Fetched {len(events)} events")

    resolutions = []
    for i, ev in enumerate(events):
        if progress_cb:
            progress_cb(i, len(events), f"Resolving {ev['slug'][:30]}...")
        price_start = _get_price_at_binance(ev["asset"], ev["window_start_utc"])
        price_end = _get_price_at_binance(ev["asset"], ev["window_end_utc"])
        outcome = resolve_outcome(price_start, price_end)
        if outcome:
            resolutions.append({
                "slug": ev["slug"],
                "asset": ev["asset"],
                "outcome": outcome,
                "price_start": price_start,
                "price_end": price_end,
                "window_start": ev["window_start_utc"],
                "window_end": ev["window_end_utc"],
                "up_token_id": ev["up_token_id"],
                "down_token_id": ev["down_token_id"],
            })
        if (i + 1) % 5 == 0:
            time.sleep(0.3)

    if progress_cb:
        progress_cb(len(events), len(events), "Saving...")

    # Load existing and merge (avoid duplicates)
    existing_events = []
    if EVENTS_FILE.exists():
        try:
            existing_events = json.loads(EVENTS_FILE.read_text())
        except Exception:
            pass

    slug_set = {e["slug"] for e in existing_events}
    for ev in events:
        if ev["slug"] not in slug_set:
            existing_events.append(ev)
            slug_set.add(ev["slug"])

    existing_res = []
    if RESOLUTIONS_FILE.exists():
        try:
            existing_res = json.loads(RESOLUTIONS_FILE.read_text())
        except Exception:
            pass
    res_by_slug = {r["slug"]: r for r in existing_res}
    for r in resolutions:
        res_by_slug[r["slug"]] = r
    merged_res = list(res_by_slug.values())

    EVENTS_FILE.write_text(json.dumps(existing_events, indent=2))
    RESOLUTIONS_FILE.write_text(json.dumps(merged_res, indent=2))

    return {"events": len(existing_events), "resolutions": len(merged_res)}


def load_resolutions() -> list[dict]:
    """Load stored resolutions."""
    if not RESOLUTIONS_FILE.exists():
        return []
    try:
        return json.loads(RESOLUTIONS_FILE.read_text())
    except Exception:
        return []


def load_events() -> list[dict]:
    """Load stored events."""
    if not EVENTS_FILE.exists():
        return []
    try:
        return json.loads(EVENTS_FILE.read_text())
    except Exception:
        return []


def get_data_stats() -> dict:
    """Return stats about stored backtest data."""
    events = load_events()
    resolutions = load_resolutions()
    slug_to_res = {r["slug"]: r for r in resolutions}
    by_asset = {}
    for ev in events:
        a = ev.get("asset", "?")
        by_asset[a] = by_asset.get(a, 0) + 1
    return {
        "total_events": len(events),
        "resolved": len(resolutions),
        "by_asset": by_asset,
    }
