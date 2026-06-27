"""Abstract price source for crypto at a timestamp (CoinGecko / Binance / Chainlink)."""
import logging
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Optional

import httpx

logger = logging.getLogger(__name__)


def _iso_to_unix_ms(iso: str) -> int:
    """Parse ISO datetime to Unix milliseconds."""
    try:
        s = iso.replace("Z", "+00:00").strip()
        dt = datetime.fromisoformat(s)
        return int(dt.timestamp() * 1000)
    except Exception:
        return 0


class PriceFeed(ABC):
    """Get a crypto price at or near a given timestamp."""

    @abstractmethod
    def get_price_at(self, asset: str, timestamp_utc_iso: str) -> Optional[float]:
        """Return price for *asset* at the given UTC ISO datetime, or None."""
        ...

    # Backwards-compatible alias
    def get_btc_price_at(self, timestamp_utc_iso: str) -> Optional[float]:
        return self.get_price_at("BTC", timestamp_utc_iso)


# ── CoinGecko ────────────────────────────────────────────────

_CG_IDS = {"BTC": "bitcoin", "ETH": "ethereum", "XRP": "ripple"}


class CoinGeckoPriceFeed(PriceFeed):
    """Use CoinGecko market_chart/range for historical price (free, no key)."""

    def __init__(self):
        self._base = "https://api.coingecko.com/api/v3"

    def get_price_at(self, asset: str, timestamp_utc_iso: str) -> Optional[float]:
        cg_id = _CG_IDS.get(asset.upper())
        if not cg_id:
            logger.warning("CoinGecko: unknown asset %s", asset)
            return None
        ts_ms = _iso_to_unix_ms(timestamp_utc_iso)
        if ts_ms <= 0:
            return None
        ts_s = ts_ms // 1000
        url = f"{self._base}/coins/{cg_id}/market_chart/range"
        params = {"vs_currency": "usd", "from": ts_s - 3600, "to": ts_s + 3600}
        try:
            with httpx.Client(timeout=15.0) as client:
                r = client.get(url, params=params)
                r.raise_for_status()
                data = r.json()
            prices = data.get("prices") or []
            if not prices:
                return None
            best = min(prices, key=lambda p: abs(p[0] - ts_ms))
            return float(best[1])
        except Exception as e:
            logger.warning("CoinGecko price fetch failed for %s: %s", asset, e)
            return None


# ── Binance ──────────────────────────────────────────────────

# Binance US (api.binance.us) works without geo-restriction from the US.
# Symbol format: BTCUSD (not BTCUSDT).
_BN_SYMBOLS = {"BTC": "BTCUSD", "ETH": "ETHUSD", "XRP": "XRPUSD"}
_BN_BASE = "https://api.binance.us/api/v3"


class BinancePriceFeed(PriceFeed):
    """Use Binance US klines for price at a timestamp (free, no key)."""

    def __init__(self):
        self._base = _BN_BASE

    def get_price_at(self, asset: str, timestamp_utc_iso: str) -> Optional[float]:
        symbol = _BN_SYMBOLS.get(asset.upper())
        if not symbol:
            logger.warning("Binance: unknown asset %s", asset)
            return None
        ts_ms = _iso_to_unix_ms(timestamp_utc_iso)
        if ts_ms <= 0:
            return None
        start_ms = (ts_ms // 60_000) * 60_000
        url = f"{self._base}/klines"
        params = {"symbol": symbol, "interval": "1m", "startTime": start_ms, "limit": 1}
        try:
            with httpx.Client(timeout=15.0) as client:
                r = client.get(url, params=params)
                r.raise_for_status()
                data = r.json()
            if not data or not isinstance(data, list) or not data[0]:
                return None
            return float(data[0][1])  # open price of the 1-min candle
        except Exception as e:
            logger.warning("Binance price fetch failed for %s: %s", asset, e)
            return None


# ── Chainlink (stub) ─────────────────────────────────────────

class ChainlinkPriceFeed(PriceFeed):
    """Chainlink Data Streams API (HMAC auth). Stub for now."""

    def __init__(self, api_key: str):
        self._api_key = api_key

    def get_price_at(self, asset: str, timestamp_utc_iso: str) -> Optional[float]:
        logger.warning("Chainlink feed not implemented; use coingecko or binance")
        return None


# ── Factory ──────────────────────────────────────────────────

def get_price_feed(source: str, chainlink_api_key: str = "") -> PriceFeed:
    """Return PriceFeed for given source (coingecko | binance | chainlink)."""
    if source == "binance":
        return BinancePriceFeed()
    if source == "chainlink" and chainlink_api_key:
        return ChainlinkPriceFeed(chainlink_api_key)
    return CoinGeckoPriceFeed()
