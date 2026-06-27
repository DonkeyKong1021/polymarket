# Twitter feed — x.com/Polymarket posts

Scripts to fetch posts from [https://x.com/Polymarket](https://x.com/Polymarket).

## Option A: Playwright scraper (full posts, no API)

Uses a headless browser to load the profile and extract **full tweet text** and links.

```bash
pip install playwright
playwright install chromium    # required: downloads the browser (run in same env as pip)
python3 twitter_feed/scrape_playwright.py
```

If X shows a login wall and you get no tweets, try with the browser visible:

```bash
HEADLESS=0 python3 twitter_feed/scrape_playwright.py
```

Fragile: X may change the DOM or block headless traffic. Use for experimentation only.

### Saving to the website

Scraped posts can be stored in the platform DB and shown in the Dashboard news feed. With the platform running (`python run_platform.py`):

```bash
python3 twitter_feed/scrape_and_save.py
```

This scrapes @Polymarket, then POSTs the results to `POST /api/news/scraped-tweets`. The feed API merges these with Substack and serves them on the site. Run periodically (e.g. daily cron); they don’t tweet often.

## Option B: test_scrape.py (API + Nitter)

1. **Twitter API v2** — If `TWITTER_BEARER_TOKEN` is set (paid tier required for timeline read).
2. **Nitter RSS** — Tries public Nitter instances (often 403 or down).
3. **Direct fetch** — Shows that plain HTTP GET returns no tweet content (JS-rendered).

```bash
export TWITTER_BEARER_TOKEN="your_bearer_token_here"   # optional; needs paid API
python3 twitter_feed/test_scrape.py
```

## Getting a Twitter API bearer token

[developer.x.com](https://developer.x.com/) → Project/App → Keys and tokens → Bearer Token. Reading user timelines requires a paid API subscription (402 otherwise).
