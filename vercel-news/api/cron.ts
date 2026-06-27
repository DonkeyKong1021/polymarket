import type { VercelRequest, VercelResponse } from "@vercel/node";
import { buildNewsDigest } from "../lib/news.js";
import { sendNewsAlerts } from "../lib/discord.js";

function envInt(name: string, fallback: number): number {
  const raw = process.env[name];
  if (!raw) return fallback;
  const n = parseInt(raw, 10);
  return Number.isFinite(n) ? n : fallback;
}

function authorize(req: VercelRequest): boolean {
  const secret = process.env.CRON_SECRET;
  if (!secret) return true;

  if (req.headers.authorization === `Bearer ${secret}`) return true;
  if (req.query.secret === secret) return true;
  return false;
}

export default async function handler(req: VercelRequest, res: VercelResponse) {
  if (req.method !== "GET" && req.method !== "POST") {
    return res.status(405).json({ error: "Method not allowed" });
  }

  if (!authorize(req)) {
    return res.status(401).json({ error: "Unauthorized" });
  }

  const webhookUrl = process.env.DISCORD_WEBHOOK_URL;
  if (!webhookUrl) {
    return res.status(500).json({ error: "DISCORD_WEBHOOK_URL is not set" });
  }

  try {
    const digest = await buildNewsDigest({
      maxArticles: envInt("MAX_ARTICLES", 8),
      maxAgeHours: envInt("MAX_AGE_HOURS", 24),
    });

    const discord = await sendNewsAlerts(webhookUrl, digest);
    if (!discord.ok) {
      return res.status(502).json({ error: "Discord webhook failed", status: discord.status });
    }

    return res.status(200).json({
      ok: true,
      sent: true,
      articles: digest.articles.length,
      usedFallback: digest.usedFallback ?? false,
      titles: digest.articles.map((a) => a.title),
      messagesSent: discord.messagesSent,
    });
  } catch (err) {
    const message = err instanceof Error ? err.message : String(err);
    return res.status(500).json({ error: message });
  }
}
