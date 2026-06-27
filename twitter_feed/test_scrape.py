#!/usr/bin/env python3
"""
Test script: prove we can fetch posts from https://x.com/Polymarket.

Uses (in order):
  1. Twitter API v2 — if TWITTER_BEARER_TOKEN is set (recommended).
  2. Nitter RSS — public instances that expose Twitter as RSS (often unreliable).

Run from repo root or twitter_feed:
  export TWITTER_BEARER_TOKEN="your_bearer_token"   # optional but recommended
  python twitter_feed/test_scrape.py
"""
import os
import re
import sys
import xml.etree.ElementTree as ET
from html import unescape

import httpx

USERNAME = "Polymarket"
BASE_URL = "https://x.com/Polymarket"
USER_AGENT = "PolymarketWhaleTracker/1.0 (test script)"

# Nitter instances that may expose RSS for a Twitter profile
NITTER_INSTANCES = [
    "https://nitter.poast.org",
    "https://nitter.privacydev.net",
]


def fetch_via_twitter_api(limit: int = 10) -> list[dict]:
    """Fetch recent tweets from @Polymarket using Twitter API v2."""
    token = os.environ.get("TWITTER_BEARER_TOKEN", "").strip()
    if not token:
        return []
    headers = {"Authorization": f"Bearer {token}", "User-Agent": USER_AGENT}
    with httpx.Client(timeout=15.0, headers=headers) as client:
        try:
            r = client.get(
                f"https://api.twitter.com/2/users/by/username/{USERNAME}",
                timeout=10.0,
            )
            r.raise_for_status()
            user_id = (r.json().get("data") or {}).get("id")
            if not user_id:
                return []
            r2 = client.get(
                f"https://api.twitter.com/2/users/{user_id}/tweets",
                params={
                    "max_results": min(limit, 20),
                    "tweet.fields": "created_at",
                    "exclude": "retweets,replies",
                },
                timeout=10.0,
            )
            r2.raise_for_status()
            tweets = r2.json().get("data") or []
            return [
                {
                    "text": (t.get("text") or "").strip(),
                    "url": f"https://x.com/{USERNAME}/status/{t.get('id', '')}",
                    "created_at": t.get("created_at", ""),
                }
                for t in tweets
                if t.get("text")
            ]
        except Exception as e:
            print(f"Twitter API error: {e}", file=sys.stderr)
            return []


def parse_nitter_rss(xml_text: str, limit: int = 10) -> list[dict]:
    """Parse Nitter RSS XML into list of post dicts."""
    posts = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return posts
    for item in root.findall(".//item") or root.findall(".//{http://purl.org/rss/1.0/}item"):
        if len(posts) >= limit:
            break
        title_el = item.find("title") or item.find("{http://purl.org/rss/1.0/}title")
        link_el = item.find("link") or item.find("{http://purl.org/rss/1.0/}link")
        date_el = item.find("pubDate") or item.find("published") or item.find("{http://purl.org/dc/elements/1.1/}date")
        title = (title_el.text or "").strip() if title_el is not None else ""
        link = (link_el.text or "").strip() if link_el is not None else ""
        if not title and not link:
            continue
        date_str = (date_el.text or "").strip() if date_el is not None else ""
        text = re.sub(r"<[^>]+>", " ", title)
        text = unescape(text)
        text = re.sub(r"\s+", " ", text).strip()
        posts.append({"text": text or "Untitled", "url": link, "created_at": date_str})
    return posts


def fetch_direct_page() -> dict:
    """Fetch x.com/Polymarket directly. Returns status and a note about what we got."""
    headers = {"User-Agent": USER_AGENT}
    with httpx.Client(timeout=10.0, follow_redirects=True, headers=headers) as client:
        try:
            r = client.get(BASE_URL)
            # X serves a shell; tweet content is loaded by JS, so we typically see no post bodies
            return {
                "status": r.status_code,
                "length": len(r.text or ""),
                "note": "Page loads but tweet content is JS-rendered; use API or Nitter RSS for posts.",
            }
        except Exception as e:
            return {"status": 0, "length": 0, "note": str(e)}


def fetch_via_nitter_rss(limit: int = 10) -> list[dict]:
    """Try to fetch @Polymarket timeline via Nitter RSS."""
    headers = {"User-Agent": USER_AGENT}
    with httpx.Client(timeout=15.0, follow_redirects=True, headers=headers) as client:
        for base in NITTER_INSTANCES:
            try:
                url = f"{base}/{USERNAME}/rss"
                r = client.get(url)
                r.raise_for_status()
                posts = parse_nitter_rss(r.text, limit=limit)
                if posts:
                    return posts
            except Exception as e:
                print(f"Nitter {base}: {e}", file=sys.stderr)
                continue
    return []


def main():
    limit = 10
    print(f"Fetching up to {limit} posts from {BASE_URL} (@{USERNAME}) ...\n")

    # 1) Try Twitter API v2
    if os.environ.get("TWITTER_BEARER_TOKEN"):
        print("Trying Twitter API v2 ...")
        posts = fetch_via_twitter_api(limit=limit)
        if posts:
            print(f"SUCCESS: Got {len(posts)} posts via Twitter API v2\n")
            for i, p in enumerate(posts, 1):
                print(f"  [{i}] {p.get('created_at', '')}")
                print(f"      {p.get('text', '')[:200]}{'…' if len(p.get('text', '') or '') > 200 else ''}")
                print(f"      {p.get('url', '')}\n")
            return 0
        print("Twitter API returned no posts (check token / permissions).\n")
    else:
        print("TWITTER_BEARER_TOKEN not set; skipping Twitter API.\n")

    # 2) Fall back to Nitter RSS
    print("Trying Nitter RSS ...")
    posts = fetch_via_nitter_rss(limit=limit)
    if posts:
        print(f"SUCCESS: Got {len(posts)} posts via Nitter RSS\n")
        for i, p in enumerate(posts, 1):
            print(f"  [{i}] {p.get('created_at', '')}")
            print(f"      {(p.get('text') or '')[:200]}{'…' if len(p.get('text') or '') > 200 else ''}")
            print(f"      {p.get('url', '')}\n")
        return 0

    # 3) Show what direct fetch of the domain returns (proof that scraping the page doesn't give posts)
    print("Direct fetch of domain (for comparison):")
    direct = fetch_direct_page()
    print(f"  GET {BASE_URL} -> {direct.get('status')}, response length {direct.get('length')} bytes")
    print(f"  {direct.get('note')}\n")

    print("FAILED: No posts retrieved. Set TWITTER_BEARER_TOKEN for reliable results.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
