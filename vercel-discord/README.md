# Polymarket → Discord (Vercel hourly cron)

Posts an hourly Polymarket digest to a Discord channel using a [webhook](https://support.discord.com/hc/en-us/articles/228383668-Intro-to-Webhooks).

Each run fetches:

- **Whale trades** — recent trades from top leaderboard wallets (same data source as your dashboard)
- **News** — latest posts from Polymarket Substack RSS feeds

> **Note:** The Playwright X scraper (`twitter_feed/scrape_playwright.py`) cannot run on Vercel serverless (no browser). This app uses public Polymarket APIs + RSS instead. For @Polymarket tweets, run the scraper locally or on GitHub Actions and POST to your platform API separately.

## Setup

### 1. Create a Discord webhook

1. Discord → your server → **Server Settings** → **Integrations** → **Webhooks**
2. **New Webhook** → pick the channel → copy **Webhook URL**

### 2. Deploy to Vercel

```bash
cd vercel-discord
npm install
npx vercel login
npx vercel link
```

Add environment variables in the [Vercel dashboard](https://vercel.com/docs/projects/environment-variables) (or via CLI):

| Variable | Required | Description |
|----------|----------|-------------|
| `DISCORD_WEBHOOK_URL` | Yes | Discord webhook URL |
| `CRON_SECRET` | Yes (prod) | Random string; Vercel Cron sends `Authorization: Bearer <CRON_SECRET>` |
| `DIGEST_MODE` | No | `whales`, `news`, or `both` (default) |
| `TOP_WHALES` | No | Leaderboard whales to scan (default `10`) |
| `MAX_TRADES` | No | Trades in message (default `8`) |
| `MIN_TRADE_NOTIONAL` | No | Min trade size in USD (default `500`) |
| `MAX_NEWS` | No | RSS items (default `5`) |

```bash
npx vercel env add DISCORD_WEBHOOK_URL
npx vercel env add CRON_SECRET
npx vercel deploy --prod
```

### 3. Schedule hourly alerts (Hobby plan)

**Vercel Hobby cannot run hourly crons** — deploy fails if `vercel.json` includes `0 * * * *`. This project omits Vercel Cron on purpose.

Use a free external scheduler to hit your endpoint **every hour**:

1. Deploy first (`npm run deploy`) and copy your production URL, e.g. `https://polymarket-xxx.vercel.app`
2. Go to [cron-job.org](https://cron-job.org) (or similar)
3. Create a job:
   - **URL:** `https://YOUR-PROJECT.vercel.app/api/cron?secret=YOUR_CRON_SECRET`
   - **Schedule:** every hour (`0 * * * *`)
   - **Method:** GET

**Optional — Vercel Pro:** add this to `vercel.json` for built-in hourly cron:

```json
{
  "crons": [{ "path": "/api/cron", "schedule": "0 * * * *" }]
}
```

## Test locally

```bash
cp .env.example .env.local
# Edit .env.local with your webhook URL and CRON_SECRET

export $(grep -v '^#' .env.local | xargs)
npx vercel dev
```

Then open:

```
http://localhost:3000/api/cron?secret=YOUR_CRON_SECRET
```

Or trigger production manually:

```
https://YOUR-PROJECT.vercel.app/api/cron?secret=YOUR_CRON_SECRET
```

## Response

Success:

```json
{
  "ok": true,
  "sent": true,
  "trades": 8,
  "news": 5,
  "stats": { "tradeCount": 42, "buyCount": 25, "sellCount": 17, "totalNotional": 125000, "highImpact": 3 }
}
```
