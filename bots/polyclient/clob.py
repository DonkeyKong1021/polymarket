"""CLOB API client for order books and midpoint."""
from typing import Any

import httpx

CLOB_URL = "https://clob.polymarket.com"


def fetch_book(token_id: str, base_url: str = CLOB_URL) -> dict[str, Any]:
    """Fetch order book for a token."""
    with httpx.Client(timeout=15.0) as client:
        resp = client.get(f"{base_url.rstrip('/')}/book", params={"token_id": token_id})
        if resp.status_code == 404:
            return {"bids": [], "asks": [], "tick_size": 0.01, "min_order_size": 0}
        resp.raise_for_status()
        data = resp.json()
    return {
        "bids": data.get("bids", []),
        "asks": data.get("asks", []),
        "tick_size": float(data.get("tick_size", 0.01)),
        "min_order_size": float(data.get("min_order_size", 0)),
    }


def fetch_midpoint(token_id: str, base_url: str = CLOB_URL, timeout: float = 8.0) -> float | None:
    """Fetch midpoint price for a token."""
    with httpx.Client(timeout=timeout) as client:
        resp = client.get(f"{base_url.rstrip('/')}/midpoint", params={"token_id": token_id})
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        data = resp.json()
    mid = data.get("mid")
    return float(mid) if mid is not None else None


def best_ask(book: dict[str, Any]) -> float | None:
    """Best ask price from orderbook."""
    asks = book.get("asks") or []
    if not asks:
        return None
    return float(asks[0].get("price", 0))


def best_bid(book: dict[str, Any]) -> float | None:
    """Best bid price from orderbook."""
    bids = book.get("bids") or []
    if not bids:
        return None
    return float(bids[0].get("price", 0))
