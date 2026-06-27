# Polymarket Daily News → Discord

Sends a **daily** news digest to Discord from Polymarket Substack RSS feeds. Works on **Vercel Hobby** (one cron job per day is allowed).

Companion to `vercel-discord/` (hourly whale trade alerts).

## What it sends

Each run posts Discord embeds for articles published in the **last 24 hours** from:

- [The Oracle](https://news.polymarket.com/)
- [Polymarket Substack](https://polymarket.substack.com/)

Schedule: **2:00 PM UTC daily** (`0 14 * * *` in `vercel.json`).

## Setup

### 1. Discord webhook

Create a webhook for your news channel (can be the same or different from whale alerts).

### 2. Local env

```bash
cd vercel-news
cp .env.example .env.local
# Edit DISCORD_WEBHOOK_URL and CRON_SECRET
```

Test locally:

```bash
npm install
npm run test:local
```

### 3. Deploy to Vercel

```bash
npx vercel login
npx vercel link    # create project e.g. polymarket-news
npx vercel env add DISCORD_WEBHOOK_URL
npx vercel env add CRON_SECRET
npm run deploy
```

Manual trigger after deploy:

```
https://YOUR-PROJECT.vercel.app/api/cron?secret=YOUR_CRON_SECRET
```

## Environment variables

| Variable | Default | Description |
|----------|---------|-------------|
| `DISCORD_WEBHOOK_URL` | — | Discord webhook (required) |
| `CRON_SECRET` | — | Auth for cron + manual runs |
| `MAX_AGE_HOURS` | `24` | Only articles from this window |
| `MAX_ARTICLES` | `8` | Max stories per digest |

## Change schedule

Edit `vercel.json`:

```json
"schedule": "0 9 * * *"
```

Examples: `0 9 * * *` = 9 AM UTC, `0 14 * * *` = 2 PM UTC.

## Two-app setup

| App | Folder | Schedule | Content |
|-----|--------|----------|---------|
| Whale alerts | `vercel-discord/` | Hourly (external cron on Hobby) | Onsight-style trade embeds |
| News alerts | `vercel-news/` | Daily (Vercel cron on Hobby) | Substack RSS digest |

Use separate Discord channels/webhooks for each if you want clean separation.
