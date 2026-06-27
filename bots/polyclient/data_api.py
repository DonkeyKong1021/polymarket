"""Data API client for trades, positions, OI, leaderboard."""
import httpx

DATA_URL = "https://data-api.polymarket.com"


def fetch_trades(market: str | None = None, user: str | None = None, limit: int = 50) -> list[dict]:
    """Fetch trades for a market or user."""
    params: dict = {"limit": limit}
    if market:
        params["market"] = market
    if user:
        params["user"] = user

    with httpx.Client(timeout=30.0) as client:
        resp = client.get(f"{DATA_URL}/trades", params=params)
        if resp.status_code != 200:
            return []
        return resp.json()


def fetch_open_interest(condition_id: str, timeout: float = 8.0) -> float | None:
    """Fetch open interest for a market."""
    with httpx.Client(timeout=timeout) as client:
        resp = client.get(f"{DATA_URL}/oi", params={"market": condition_id})
        if resp.status_code != 200:
            return None
        data = resp.json()
    if isinstance(data, list) and data:
        return data[0].get("value")
    return None


def fetch_top_holders(condition_id: str) -> list[dict]:
    """Fetch top position holders for a market."""
    with httpx.Client(timeout=15.0) as client:
        resp = client.get(f"{DATA_URL}/top-holders", params={"market": condition_id})
        if resp.status_code != 200:
            return []
        return resp.json()


def fetch_user_positions(user: str, event_id: int | None = None, limit: int = 20) -> list[dict]:
    """Fetch positions for a user."""
    params: dict = {"user": user, "limit": limit}
    if event_id:
        params["eventId"] = event_id

    with httpx.Client(timeout=15.0) as client:
        resp = client.get(f"{DATA_URL}/positions", params=params)
        if resp.status_code != 200:
            return []
        return resp.json()


def fetch_leaderboard(
    category: str = "OVERALL",
    time_period: str = "WEEK",
    order_by: str = "PNL",
    limit: int = 25,
    offset: int = 0,
) -> list[dict]:
    """Fetch trader leaderboard."""
    params = {
        "category": category,
        "timePeriod": time_period,
        "orderBy": order_by,
        "limit": limit,
        "offset": offset,
    }
    with httpx.Client(timeout=30.0) as client:
        resp = client.get(f"{DATA_URL}/v1/leaderboard", params=params)
        resp.raise_for_status()
        return resp.json()
