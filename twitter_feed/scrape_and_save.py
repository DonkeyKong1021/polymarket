#!/usr/bin/env python3
"""
Run the Playwright scraper and save results to the platform DB via the API.

Start the platform first (python run_platform.py), then run:

  python twitter_feed/scrape_and_save.py

Optionally set API_BASE_URL (default http://127.0.0.1:8000).
"""
import os
import sys

try:
    import httpx
except ImportError:
    print("httpx not installed. Run: pip install httpx", file=sys.stderr)
    sys.exit(1)

# Import scraper from same package
from scrape_playwright import scrape_with_playwright

API_BASE = os.environ.get("API_BASE_URL", "http://127.0.0.1:8000")


def main():
    print("Scraping @Polymarket ...")
    tweets = scrape_with_playwright(max_tweets=30)
    if not tweets:
        print("No tweets scraped.", file=sys.stderr)
        return 1

    print(f"Scraped {len(tweets)} post(s). Saving to {API_BASE} ...")
    payload = [
        {"text": t["text"], "url": t["url"], "created_at": t.get("created_at") or ""}
        for t in tweets
    ]
    try:
        r = httpx.post(
            f"{API_BASE}/api/news/scraped-tweets",
            json=payload,
            timeout=30.0,
        )
        r.raise_for_status()
        data = r.json()
        print(f"Saved {data.get('saved', 0)} post(s) to the news table.")
        return 0
    except httpx.ConnectError:
        print(f"Could not reach {API_BASE}. Is the platform running? (python run_platform.py)", file=sys.stderr)
        return 1
    except Exception as e:
        print(f"Error saving: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
