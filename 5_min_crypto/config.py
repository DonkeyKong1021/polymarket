"""Configuration from environment."""
import os
from dotenv import load_dotenv

load_dotenv()

GAMMA_BASE_URL = os.getenv("GAMMA_BASE_URL", "https://gamma-api.polymarket.com")
CLOB_BASE_URL = os.getenv("CLOB_BASE_URL", "https://clob.polymarket.com")
PRICE_SOURCE = os.getenv("PRICE_SOURCE", "binance")  # binance | coingecko | chainlink
CHAINLINK_API_KEY = os.getenv("CHAINLINK_API_KEY", "")
BTC_5M_SERIES_ID = 10684
