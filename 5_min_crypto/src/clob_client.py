"""CLOB API client for orderbook and midpoint (read-only, no auth)."""
import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)

EMPTY_BOOK: dict[str, Any] = {"bids": [], "asks": [], "min_order_size": 0, "tick_size": 0.01}


def fetch_book(
    token_id: str,
    base_url: str | None = None,
) -> dict[str, Any]:
    """Fetch order book for a token. Returns bids, asks, min_order_size, tick_size.

    Returns empty book on 404 (closed market) or error.
    """
    base_url = base_url or "https://clob.polymarket.com"
    url = f"{base_url.rstrip('/')}/book"
    params = {"token_id": token_id}
    try:
        with httpx.Client(timeout=15.0) as client:
            r = client.get(url, params=params)
            if r.status_code == 404:
                return dict(EMPTY_BOOK)
            r.raise_for_status()
            data = r.json()
        return {
            "bids": data.get("bids", []),
            "asks": data.get("asks", []),
            "min_order_size": float(data.get("min_order_size", 0)),
            "tick_size": float(data.get("tick_size", 0.01)),
        }
    except httpx.HTTPStatusError:
        raise
    except Exception as e:
        logger.debug("Book fetch failed for %s: %s", token_id[:20], e)
        return dict(EMPTY_BOOK)


def fetch_midpoint(
    token_id: str,
    base_url: str | None = None,
) -> float | None:
    """Fetch midpoint price for a token. Returns None if unavailable or 404."""
    base_url = base_url or "https://clob.polymarket.com"
    url = f"{base_url.rstrip('/')}/midpoint"
    params = {"token_id": token_id}
    try:
        with httpx.Client(timeout=15.0) as client:
            r = client.get(url, params=params)
            if r.status_code == 404:
                return None
            r.raise_for_status()
            data = r.json()
        mid = data.get("mid")
        if mid is None:
            return None
        return float(mid)
    except Exception:
        return None


def best_ask(book: dict[str, Any]) -> float | None:
    """Best ask price from orderbook. Asks are sorted ascending."""
    asks = book.get("asks") or []
    if not asks:
        return None
    return float(asks[0].get("price", 0))


def best_bid(book: dict[str, Any]) -> float | None:
    """Best bid price from orderbook. Bids are sorted descending."""
    bids = book.get("bids") or []
    if not bids:
        return None
    return float(bids[0].get("price", 0))
