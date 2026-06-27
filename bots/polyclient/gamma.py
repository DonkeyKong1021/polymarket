"""Gamma API client for discovering events and markets."""
import json
from typing import Any

import httpx

GAMMA_URL = "https://gamma-api.polymarket.com"


def fetch_events(
    base_url: str = GAMMA_URL,
    active: bool = True,
    closed: bool = False,
    tag_id: int | None = None,
    limit: int = 20,
) -> list[dict]:
    """Fetch events from Gamma API."""
    params: dict[str, Any] = {
        "active": str(active).lower(),
        "closed": str(closed).lower(),
        "limit": limit,
    }
    if tag_id is not None:
        params["tag_id"] = tag_id

    with httpx.Client(timeout=30.0) as client:
        resp = client.get(f"{base_url.rstrip('/')}/events", params=params)
        resp.raise_for_status()
        return resp.json()


def fetch_events_by_tag(tag_id: int, closed: bool = False, limit: int = 20) -> list[dict]:
    """Fetch events filtered by tag (e.g. 102892 for 5M crypto)."""
    return fetch_events(tag_id=tag_id, closed=closed, limit=limit)


def fetch_live_markets(
    num: int = 3,
    gamma_url: str = GAMMA_URL,
    clob_url: str = "https://clob.polymarket.com",
) -> list[tuple[str, str]]:
    """Fetch multiple live markets. Returns [(token_id, label), ...]."""
    results = []
    with httpx.Client(timeout=30.0) as client:
        resp = client.get(f"{gamma_url}/events", params={
            "active": "true", "closed": "false", "limit": 30,
        })
        resp.raise_for_status()
        events = resp.json()

        for ev in events:
            if len(results) >= num:
                break
            for m in ev.get("markets") or []:
                if len(results) >= num:
                    break
                if not m.get("enableOrderBook"):
                    continue
                raw = m.get("clobTokenIds", "[]")
                tokens = json.loads(raw) if isinstance(raw, str) else raw
                if not tokens:
                    continue
                try:
                    check = client.get(f"{clob_url}/book", params={"token_id": tokens[0]})
                    if check.status_code == 200:
                        label = (m.get("question") or ev.get("title") or "?")[:80]
                        results.append((tokens[0], label))
                except Exception:
                    continue

    return results


def fetch_market_tokens(
    gamma_url: str = GAMMA_URL,
    clob_url: str = "https://clob.polymarket.com",
) -> tuple[list[str], str, str | None]:
    """Fetch YES and NO token IDs from a live market.

    Returns (token_ids, label, condition_id).
    """
    with httpx.Client(timeout=30.0) as client:
        resp = client.get(f"{gamma_url}/events", params={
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
                if len(tokens) != 2:
                    continue
                try:
                    check = client.get(f"{clob_url}/book", params={"token_id": tokens[0]})
                    if check.status_code == 200:
                        label = m.get("question", ev.get("title", "?"))
                        condition_id = m.get("conditionId")
                        return tokens, label, condition_id
                except Exception:
                    continue

    raise SystemExit("No active market with a live CLOB order book found!")
