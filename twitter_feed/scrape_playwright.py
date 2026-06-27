#!/usr/bin/env python3
"""
Scrape full posts from https://x.com/Polymarket using Playwright (browser automation).

Gets full tweet text and links. X may show a login wall for headless visitors;
if no tweets load, try running headed (HEADLESS=0) or add saved session cookies.

  pip install playwright
  playwright install chromium

  python twitter_feed/scrape_playwright.py
  HEADLESS=0 python twitter_feed/scrape_playwright.py   # show browser (sometimes helps)
"""
import os
import sys

# Optional: run from repo root or from twitter_feed
try:
    from playwright.sync_api import sync_playwright
except ImportError:
    print("Playwright not installed. Run: pip install playwright", file=sys.stderr)
    print("Then install the browser: playwright install chromium", file=sys.stderr)
    sys.exit(1)

USERNAME = "Polymarket"
PROFILE_URL = "https://x.com/Polymarket"
MAX_TWEETS = 20
HEADLESS = os.environ.get("HEADLESS", "1") != "0"
WAIT_TIMEOUT_MS = 25_000


def extract_tweets(page) -> list[dict]:
    """Extract full tweet text and links from the current page."""
    tweets = []
    # X uses article[data-testid="tweet"] for each tweet
    articles = page.query_selector_all('article[data-testid="tweet"]')
    seen_texts: set[str] = set()

    for article in articles:
        try:
            # Full tweet text (data-testid="tweetText" spans the whole content)
            text_el = article.query_selector('[data-testid="tweetText"]')
            text = ""
            if text_el:
                text = (text_el.inner_text() or "").strip()
            if not text or text in seen_texts:
                continue
            seen_texts.add(text)

            # Link to tweet: look for a[href*="/status/"]
            link_el = article.query_selector('a[href*="/status/"]')
            link = link_el.get_attribute("href") if link_el else ""
            if link and not link.startswith("http"):
                link = "https://x.com" + (link if link.startswith("/") else "/" + link)

            # Optional: time/date (often in a datetime or "time" link)
            time_el = article.query_selector('time')
            date_str = time_el.get_attribute("datetime") if time_el else ""

            tweets.append({"text": text, "url": link, "created_at": date_str})
        except Exception:
            continue

    return tweets


def scrape_with_playwright(max_tweets: int = MAX_TWEETS) -> list[dict]:
    all_tweets: list[dict] = []
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=HEADLESS,
            args=["--no-sandbox", "--disable-setuid-sandbox"] if HEADLESS else [],
        )
        context = browser.new_context(
            viewport={"width": 1280, "height": 800},
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            locale="en-US",
        )
        page = context.new_page()

        try:
            page.goto(PROFILE_URL, wait_until="domcontentloaded", timeout=15000)
            # Wait for timeline: either tweets or a sign-in prompt
            page.wait_for_selector(
                'article[data-testid="tweet"], [data-testid="emptyState"], [data-testid="login"], a[href*="/i/flow/login"]',
                timeout=WAIT_TIMEOUT_MS,
            )
            # Short wait for any lazy-loaded tweets
            page.wait_for_timeout(3000)

            all_tweets = extract_tweets(page)

            # Optionally scroll to load more (X infinite-scrolls)
            for _ in range(2):
                if len(all_tweets) >= max_tweets:
                    break
                page.evaluate("window.scrollBy(0, window.innerHeight)")
                page.wait_for_timeout(2000)
                more = extract_tweets(page)
                for t in more:
                    if t["text"] not in {x["text"] for x in all_tweets}:
                        all_tweets.append(t)
                if len(more) == 0:
                    break

            all_tweets = all_tweets[:max_tweets]
        except Exception as e:
            print(f"Playwright error: {e}", file=sys.stderr)
        finally:
            browser.close()

    return all_tweets


def main():
    print(f"Scraping full posts from {PROFILE_URL} (Playwright, headless={HEADLESS}) ...\n")
    tweets = scrape_with_playwright(max_tweets=MAX_TWEETS)

    if not tweets:
        print("No tweets found. X may be showing a login wall or the page structure changed.")
        print("Try: HEADLESS=0 python twitter_feed/scrape_playwright.py to see the browser.", file=sys.stderr)
        return 1

    print(f"Got {len(tweets)} full post(s):\n")
    for i, t in enumerate(tweets, 1):
        print(f"--- Post {i} ---")
        print(t.get("text", ""))
        if t.get("url"):
            print(t["url"])
        if t.get("created_at"):
            print(f"  ({t['created_at']})")
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
