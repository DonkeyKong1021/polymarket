import type { VercelRequest, VercelResponse } from "@vercel/node";
import { buildDigest } from "../lib/polymarket.js";
import { sendWhaleAlerts } from "../lib/discord.js";

function envInt(name: string, fallback: number): number {
  const raw = process.env[name];
  if (!raw) return fallback;
  const n = parseInt(raw, 10);
  return Number.isFinite(n) ? n : fallback;
}

function authorize(req: VercelRequest): boolean {
  const secret = process.env.CRON_SECRET;
  if (!secret) return true;

  const auth = req.headers.authorization;
  if (auth === `Bearer ${secret}`) return true;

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
    return res.status(500).json({
      error: "DISCORD_WEBHOOK_URL is not set in Vercel environment variables",
    });
  }

  const mode = (process.env.DIGEST_MODE || "whales").toLowerCase();
  const includeWhales = mode === "whales" || mode === "both";

  try {
    const digest = await buildDigest({
      topWhales: envInt("TOP_WHALES", 10),
      tradesPerWhale: 5,
      maxTrades: envInt("MAX_TRADES", 8),
      minNotional: envInt("MIN_TRADE_NOTIONAL", 500),
      maxNews: envInt("MAX_NEWS", 5),
      includeWhales,
      includeNews: mode === "news" || mode === "both",
    });

    if (!includeWhales || !digest.trades.length) {
      return res.status(200).json({
        ok: true,
        sent: false,
        message: "No qualifying whale trades to alert",
        trades: 0,
        stats: digest.stats,
      });
    }

    const discord = await sendWhaleAlerts(webhookUrl, digest.trades);

    if (!discord.ok) {
      return res.status(502).json({ error: "Discord webhook failed", status: discord.status });
    }

    return res.status(200).json({
      ok: true,
      sent: true,
      trades: digest.trades.length,
      messagesSent: discord.messagesSent,
      stats: digest.stats,
    });
  } catch (err) {
    const message = err instanceof Error ? err.message : String(err);
    return res.status(500).json({ error: message });
  }
}
