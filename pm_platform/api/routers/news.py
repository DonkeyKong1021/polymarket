"""News & social feed from Polymarket — Substack RSS, X (API, Nitter RSS, or scraped table)."""
import logging
import os
import re
import xml.etree.ElementTree as ET
from time import time
from html import unescape

logger = logging.getLogger(__name__)

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel
import httpx

from pm_platform.db import SessionLocal, get_db
from pm_platform.db.models import XPost
from sqlalchemy.orm import Session

router = APIRouter()


class ScrapedTweetItem(BaseModel):
    text: str
    url: str
    created_at: str = ""


def _tweet_id_from_url(url: str) -> str | None:
    m = re.search(r"/status/(\d+)", url or "")
    return m.group(1) if m else None

# Cache: { "items": [...], "ts": unix }
_news_cache: dict | None = None
_NEWS_CACHE_TTL = 60  # 1 min so scraped posts show up soon after scrape_and_save

# Polymarket Substack RSS (primary)
_SUBSTACK_FEEDS = [
    ("The Oracle by Polymarket (Substack)", "https://news.polymarket.com/feed"),
    ("Polymarket (Substack)", "https://polymarket.substack.com/feed"),
]

# X/Twitter @Polymarket: optional API (set TWITTER_BEARER_TOKEN) or Nitter RSS
_NITTER_INSTANCES = [
    "https://nitter.poast.org",
    "https://nitter.privacydev.net",
]
_X_FEED_LABEL = "Polymarket (X)"
_TWITTER_USERNAME = "Polymarket"

# Request as a feed reader so Substack/servers don't block
_HTTP_HEADERS = {"User-Agent": "PolymarketWhaleTracker/1.0 (RSS; +https://github.com)"}


def _strip_html(html: str, max_len: int = 200) -> str:
    if not html:
        return ""
    text = re.sub(r"<[^>]+>", " ", html)
    text = unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    return (text[: max_len - 1] + "…") if len(text) > max_len else text


def _parse_rss_items(xml_text: str, source_label: str, limit: int = 15) -> list[dict]:
    """Parse RSS/Atom XML and return list of { source, title, link, date, snippet }."""
    items = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return items

    # RSS 2.0: channel/item
    for item in root.findall(".//item") or root.findall(".//{http://purl.org/rss/1.0/}item"):
        if len(items) >= limit:
            break
        title_el = item.find("title") or item.find("{http://purl.org/rss/1.0/}title")
        link_el = item.find("link") or item.find("{http://purl.org/rss/1.0/}link")
        date_el = item.find("pubDate") or item.find("published") or item.find("{http://purl.org/dc/elements/1.1/}date")
        desc_el = item.find("description") or item.find("summary") or item.find("{http://purl.org/rss/1.0/}description")

        title = (title_el.text or "").strip() if title_el is not None else ""
        link = (link_el.text or "").strip() if link_el is not None else ""
        if not title and not link:
            continue
        date_str = (date_el.text or "").strip() if date_el is not None else ""
        raw_desc = (desc_el.text or (ET.tostring(desc_el, encoding="unicode", method="text") if desc_el is not None else "")) if desc_el is not None else ""
        snippet = _strip_html(raw_desc)
        items.append({
            "source": source_label,
            "title": title or "Untitled",
            "link": link,
            "date": date_str,
            "snippet": snippet[:200] if snippet else "",
        })

    # Atom: entry
    for entry in root.findall(".//{http://www.w3.org/2005/Atom}entry"):
        if len(items) >= limit:
            break
        title_el = entry.find("{http://www.w3.org/2005/Atom}title")
        link_el = entry.find("{http://www.w3.org/2005/Atom}link")
        date_el = entry.find("{http://www.w3.org/2005/Atom}published") or entry.find("{http://www.w3.org/2005/Atom}updated")
        summary_el = entry.find("{http://www.w3.org/2005/Atom}summary") or entry.find("{http://www.w3.org/2005/Atom}content")

        title = (title_el.text or "").strip() if title_el is not None else ""
        link = (link_el.get("href") or "").strip() if link_el is not None else ""
        if not title and not link:
            continue
        date_str = (date_el.text or "").strip() if date_el is not None else ""
        snippet = _strip_html(summary_el.text or (ET.tostring(summary_el, encoding="unicode", method="text") if summary_el is not None else ""))
        items.append({
            "source": source_label,
            "title": title or "Untitled",
            "link": link,
            "date": date_str,
            "snippet": snippet[:200] if snippet else "",
        })

    return items


def _parse_date_to_ts(date_str: str) -> float:
    """Parse RSS date string to Unix timestamp for sorting. Returns 0 if unparseable."""
    if not date_str:
        return 0.0
    s = date_str.replace("Z", "+00:00").strip()
    # Strip fractional seconds so strptime works (e.g. Twitter API 2024-01-15T12:00:00.000Z)
    if "." in s:
        if "+" in s:
            s = s.split(".")[0] + s[s.index("+"):]
        elif s.endswith("+00:00"):
            s = s.split(".")[0] + "+00:00"
    try:
        from datetime import datetime, timezone
        for fmt in ("%a, %d %b %Y %H:%M:%S %Z", "%a, %d %b %Y %H:%M:%S %z", "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%d %H:%M:%S%z"):
            try:
                dt = datetime.strptime(s, fmt)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                return dt.timestamp()
            except ValueError:
                continue
    except Exception:
        pass
    return 0.0


async def _fetch_twitter_tweets(client: httpx.AsyncClient, limit: int = 20) -> list[dict]:
    """Fetch recent tweets from @Polymarket via Twitter API v2 when TWITTER_BEARER_TOKEN is set."""
    token = os.environ.get("TWITTER_BEARER_TOKEN", "").strip()
    if not token:
        return []
    headers = {"Authorization": f"Bearer {token}", **_HTTP_HEADERS}
    try:
        # Resolve username to user id
        r = await client.get(
            f"https://api.twitter.com/2/users/by/username/{_TWITTER_USERNAME}",
            headers=headers,
            timeout=10.0,
        )
        r.raise_for_status()
        data = r.json()
        user_id = (data.get("data") or {}).get("id")
        if not user_id:
            return []
        # Fetch recent tweets (exclude retweets and replies for cleaner feed)
        r2 = await client.get(
            f"https://api.twitter.com/2/users/{user_id}/tweets",
            headers=headers,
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
                "source": _X_FEED_LABEL,
                "title": (t.get("text") or "").strip()[:280],
                "link": f"https://x.com/{_TWITTER_USERNAME}/status/{t.get('id', '')}",
                "date": t.get("created_at", ""),
                "snippet": "",
            }
            for t in tweets
            if t.get("text")
        ]
    except Exception:
        return []


def _relative_time(date_str: str) -> str:
    """Rough relative time for display (e.g. '2h ago', '3d ago')."""
    if not date_str:
        return ""
    s = date_str.replace("Z", "+00:00").strip()
    # Strip fractional seconds so strptime works (e.g. 2026-02-14T10:00:36.000Z)
    if "." in s:
        if "+" in s:
            s = s.split(".")[0] + s[s.index("+"):]
        elif s.endswith("+00:00"):
            s = s.split(".")[0] + "+00:00"
    try:
        from datetime import datetime, timezone
        # Try common formats
        for fmt in ("%a, %d %b %Y %H:%M:%S %Z", "%a, %d %b %Y %H:%M:%S %z", "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%SZ"):
            try:
                dt = datetime.strptime(s, fmt)
                break
            except ValueError:
                continue
        else:
            return ""
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        now = datetime.now(timezone.utc)
        delta = now - dt
        sec = delta.total_seconds()
        if sec < 60:
            return "just now"
        if sec < 3600:
            return f"{int(sec // 60)}m ago"
        if sec < 86400:
            return f"{int(sec // 3600)}h ago"
        if sec < 604800:
            return f"{int(sec // 86400)}d ago"
        return f"{int(sec // 604800)}w ago"
    except Exception:
        return date_str[:20] if date_str else ""


def _load_scraped_posts_from_db() -> list[dict]:
    """Load scraped X posts from DB so they always show when present."""
    out: list[dict] = []
    try:
        db = SessionLocal()
        try:
            for row in db.query(XPost).order_by(XPost.scraped_at.desc()).limit(50).all():
                out.append({
                    "source": "Polymarket",
                    "title": row.text or "",
                    "link": row.url or "",
                    "date": row.created_at or "",
                    "snippet": (row.text or "")[:200],
                })
        finally:
            db.close()
    except Exception as e:
        logger.warning("Failed to load scraped posts from DB: %s", e)
    return out


@router.get("/feed")
async def get_news_feed(limit: int = 25):
    """Latest news and updates from Polymarket (Substack RSS + scraped X posts). Cached 1 min."""
    global _news_cache
    now = time()
    if _news_cache is not None and (now - _news_cache.get("ts", 0)) < _NEWS_CACHE_TTL:
        items = _news_cache.get("items", [])[:limit]
        return JSONResponse(
            content={"items": items, "source": "cache"},
            headers={"Cache-Control": "no-cache, max-age=0"},
        )

    # Load scraped posts first so they always appear when DB has data
    all_items: list[dict] = _load_scraped_posts_from_db()

    async with httpx.AsyncClient(timeout=15.0, follow_redirects=True, headers=_HTTP_HEADERS) as client:
        # Substack: use first successful feed
        for source_label, url in _SUBSTACK_FEEDS:
            try:
                r = await client.get(url)
                r.raise_for_status()
                parsed = _parse_rss_items(r.text, source_label, limit=limit)
                if parsed:
                    all_items.extend(parsed)
                    break
            except Exception:
                continue

        # X/Twitter @Polymarket: prefer Twitter API v2 if bearer token set, else Nitter RSS
        twitter_items = await _fetch_twitter_tweets(client, limit=20)
        if twitter_items:
            all_items.extend(twitter_items)
        else:
            for base in _NITTER_INSTANCES:
                try:
                    url = f"{base}/Polymarket/rss"
                    r = await client.get(url)
                    r.raise_for_status()
                    parsed = _parse_rss_items(r.text, _X_FEED_LABEL, limit=20)
                    if parsed:
                        all_items.extend(parsed)
                        break
                except Exception:
                    continue

    # Sort by date descending (newest first), dedupe by link
    seen_links: set[str] = set()
    for it in all_items:
        it["ts"] = _parse_date_to_ts(it.get("date", ""))
        it["relative_time"] = _relative_time(it.get("date", ""))
    all_items.sort(key=lambda x: -x.get("ts", 0))
    unique: list[dict] = []
    for it in all_items:
        link = (it.get("link") or "").strip()
        if link and link not in seen_links:
            seen_links.add(link)
            unique.append(it)
    all_items = unique

    if not all_items:
        all_items = [
            {"source": "Polymarket", "title": "The Oracle by Polymarket", "link": "https://news.polymarket.com/", "date": "", "snippet": "News and insights from the prediction market platform.", "ts": 0, "relative_time": ""},
            {"source": "Polymarket", "title": "Polymarket on X", "link": "https://x.com/Polymarket", "date": "", "snippet": "Follow @Polymarket for markets, product updates, and events.", "ts": 0, "relative_time": ""},
        ]

    _news_cache = {"items": all_items, "ts": now}
    return JSONResponse(
        content={"items": all_items[:limit], "source": "live"},
        headers={"Cache-Control": "no-cache, max-age=0"},
    )


@router.get("/scraped")
def get_scraped_posts(db: Session = Depends(get_db)):
    """Return scraped X posts from DB (for debugging). If count is 0, run scrape_and_save.py with platform running."""
    rows = db.query(XPost).order_by(XPost.scraped_at.desc()).limit(20).all()
    return {
        "count": db.query(XPost).count(),
        "posts": [
            {"tweet_id": r.tweet_id, "title": (r.text or "")[:80], "url": r.url}
            for r in rows
        ],
    }


@router.post("/scraped-tweets")
def save_scraped_tweets(
    items: list[ScrapedTweetItem],
    db: Session = Depends(get_db),
):
    """Upsert scraped X posts (from Playwright). Call after running twitter_feed/scrape_and_save.py."""
    global _news_cache
    saved = 0
    for it in items:
        tweet_id = _tweet_id_from_url(it.url)
        if not tweet_id:
            continue
        existing = db.query(XPost).filter(XPost.tweet_id == tweet_id).first()
        if existing:
            existing.text = it.text
            existing.url = it.url
            existing.created_at = it.created_at or existing.created_at
        else:
            db.add(
                XPost(tweet_id=tweet_id, text=it.text, url=it.url, created_at=it.created_at or None)
            )
        saved += 1
    db.commit()
    _news_cache = None  # invalidate so next GET picks up new posts
    return {"saved": saved}
