"""Live order placement for 5-min crypto bot. Requires py-clob-client and wallet config."""
import logging
import os
from typing import NamedTuple

from .models import PaperOrder

logger = logging.getLogger(__name__)


class LiveTraderConfig(NamedTuple):
    """Wallet and API config for live trading."""
    private_key: str
    funder: str
    chain_id: int = 137
    host: str = "https://clob.polymarket.com"
    max_size: float = 10.0  # Safety cap per order
    signature_type: int = 1  # 1=Email/Magic, 2=Browser wallet, 0=EOA


def _get_config() -> LiveTraderConfig | None:
    """Load config from environment."""
    key = os.environ.get("POLYMARKET_PRIVATE_KEY")
    funder = os.environ.get("POLYMARKET_FUNDER")
    if not key or not funder:
        return None
    max_size = float(os.environ.get("POLYMARKET_MAX_SIZE", "10.0"))
    return LiveTraderConfig(
        private_key=key,
        funder=funder,
        max_size=max_size,
    )


def place_order(order: PaperOrder, max_size: float | None = None) -> bool:
    """Place a single order on CLOB. Returns success."""
    config = _get_config()
    if not config:
        logger.error("POLYMARKET_PRIVATE_KEY and POLYMARKET_FUNDER not set")
        return False

    size = min(order.size, max_size or config.max_size)
    if size <= 0:
        logger.warning("Order size <= 0, skipping")
        return False

    try:
        from py_clob_client.client import ClobClient
        from py_clob_client.clob_types import OrderArgs, OrderType
        from py_clob_client.order_builder.constants import BUY, SELL

        client = ClobClient(
            config.host,
            key=config.private_key,
            chain_id=config.chain_id,
            signature_type=config.signature_type,
            funder=config.funder,
        )
        client.set_api_creds(client.create_or_derive_api_creds())

        side = BUY if order.side == "Up" or order.side == "BUY" else SELL
        order_args = OrderArgs(
            price=round(order.price, 2),
            size=size,
            side=side,
            token_id=order.token_id,
        )
        signed = client.create_order(order_args)
        resp = client.post_order(signed, OrderType.GTC)

        if not resp.get("success", True):
            msg = resp.get("errorMsg", "unknown")
            logger.error("Order failed: %s", msg)
            return False

        logger.info("LIVE order: %s [%s] %s @ %.4f x %.2f", order.event_slug, order.asset,
                    order.side, order.price, size)
        return True

    except ImportError:
        logger.error("pip install py-clob-client for live trading")
        return False
    except Exception as e:
        logger.exception("Place order failed: %s", e)
        return False


def place_orders(orders: list[PaperOrder], max_size: float | None = None) -> int:
    """Place multiple orders. Returns count of successes."""
    success = 0
    for o in orders:
        if place_order(o, max_size=max_size):
            success += 1
    return success
