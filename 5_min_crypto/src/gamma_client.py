"""Gamma API client for discovering 5-minute Up/Down events (BTC, ETH, XRP)."""
import json
import logging
from datetime import datetime, timezone
from typing import List

import httpx

from .models import FiveMinEvent

logger = logging.getLogger(__name__)

# ── Asset registry ───────────────────────────────────────────
# Each asset has a series slug (used to filter Gamma results) and a
# Binance/CoinGecko symbol for price resolution.

ASSET_SERIES: dict[str, dict] = {
    "BTC": {
        "series_slug": "btc-up-or-down-5m",
        "binance_symbol": "BTCUSDT",
        "coingecko_id": "bitcoin",
    },
    "ETH": {
        "series_slug": "eth-up-or-down-5m",
        "binance_symbol": "ETHUSDT",
        "coingecko_id": "ethereum",
    },
    "XRP": {
        "series_slug": "xrp-up-or-down-5m",
        "binance_symbol": "XRPUSDT",
        "coingecko_id": "ripple",
    },
}

# Tag 102892 = "5M" on Gamma; includes all 5-minute events for all assets.
TAG_5M = 102892


def _parse_token_ids(clob_token_ids: str) -> List[str]:
    """Parse clobTokenIds JSON string; order is [Up, Down]."""
    raw = json.loads(clob_token_ids) if isinstance(clob_token_ids, str) else clob_token_ids
    return [str(t) for t in raw]


def _slug_to_asset(series_slug: str) -> str | None:
    """Map series slug to asset name."""
    for asset, info in ASSET_SERIES.items():
        if info["series_slug"] == series_slug:
            return asset
    return None


def _event_to_model(
    event: dict,
    allowed_assets: set[str] | None = None,
    require_orderbook: bool = True,
) -> FiveMinEvent | None:
    """Convert Gamma event payload to FiveMinEvent. Returns None if invalid."""
    series_slug = event.get("seriesSlug", "")
    asset = _slug_to_asset(series_slug)
    if asset is None:
        return None
    if allowed_assets and asset not in allowed_assets:
        return None
    markets = event.get("markets") or []
    if not markets:
        return None
    m = markets[0]
    if require_orderbook and not m.get("enableOrderBook"):
        return None
    token_ids = m.get("clobTokenIds")
    if not token_ids:
        return None
    ids = _parse_token_ids(token_ids)
    if len(ids) != 2:
        return None
    window_start = m.get("eventStartTime") or event.get("startTime") or ""
    window_end = m.get("endDate") or event.get("endDate") or ""
    if not window_start or not window_end:
        return None
    return FiveMinEvent(
        event_id=str(event.get("id", "")),
        slug=event.get("slug", ""),
        market_id=str(m.get("id", "")),
        up_token_id=ids[0],
        down_token_id=ids[1],
        window_start_utc=window_start,
        window_end_utc=window_end,
        asset=asset,
    )


def fetch_events(
    assets: list[str] | None = None,
    closed: bool = False,
    limit: int = 100,
    base_url: str | None = None,
) -> List[FiveMinEvent]:
    """Fetch 5-min events for given assets. Default: BTC only.

    When fetching closed events, we relax the enableOrderBook requirement
    (closed markets have it disabled).
    """
    base_url = base_url or "https://gamma-api.polymarket.com"
    allowed = set(assets) if assets else {"BTC"}
    url = f"{base_url.rstrip('/')}/events"
    params = {"tag_id": TAG_5M, "closed": str(closed).lower(), "limit": limit}
    with httpx.Client(timeout=30.0) as client:
        r = client.get(url, params=params)
        r.raise_for_status()
        data = r.json()
    if not isinstance(data, list):
        return []
    require_ob = not closed  # closed markets don't need orderbook
    out = []
    for ev in data:
        model = _event_to_model(ev, allowed, require_orderbook=require_ob)
        if model:
            out.append(model)
    logger.info("Fetched %d events for %s (closed=%s)", len(out), ",".join(sorted(allowed)), closed)
    return out


# Backwards-compatible alias used by run_dry.py
def fetch_events_by_series(
    series_id: int,
    closed: bool = False,
    limit: int = 100,
    base_url: str | None = None,
) -> List[FiveMinEvent]:
    """Legacy wrapper: fetch BTC 5m events."""
    return fetch_events(assets=["BTC"], closed=closed, limit=limit, base_url=base_url)


def fetch_event_by_slug(slug: str, base_url: str | None = None) -> FiveMinEvent | None:
    """Fetch a single event by slug. Returns normalized FiveMinEvent or None."""
    base_url = base_url or "https://gamma-api.polymarket.com"
    url = f"{base_url.rstrip('/')}/events/slug/{slug}"
    with httpx.Client(timeout=30.0) as client:
        r = client.get(url)
        r.raise_for_status()
        event = r.json()
    return _event_to_model(event)


def is_window_tradeable(event: FiveMinEvent, buffer_sec: int = 30) -> bool:
    """True if the event window has NOT yet started (with optional buffer)."""
    try:
        start_dt = datetime.fromisoformat(event.window_start_utc.replace("Z", "+00:00"))
        now = datetime.now(timezone.utc)
        return now.timestamp() < start_dt.timestamp() + buffer_sec
    except Exception:
        return False
