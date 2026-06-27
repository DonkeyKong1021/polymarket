import type { WhaleTrade } from "./polymarket.js";

const EMBED_COLOR = 0xff5c5c;
const MAX_EMBEDS_PER_MESSAGE = 10;
const PROFILE_BASE = "https://polymarket.com/profile";

export type SendResult = {
  ok: boolean;
  status: number;
  messagesSent: number;
};

export async function sendWhaleAlerts(
  webhookUrl: string,
  trades: WhaleTrade[],
): Promise<SendResult> {
  if (!trades.length) {
    const result = await sendWebhook(webhookUrl, []);
    return { ok: result.ok, status: result.status, messagesSent: result.ok ? 1 : 0 };
  }

  const embeds = trades.map(buildWhaleAlertEmbed);
  let messagesSent = 0;
  let lastStatus = 204;

  for (let i = 0; i < embeds.length; i += MAX_EMBEDS_PER_MESSAGE) {
    const batch = embeds.slice(i, i + MAX_EMBEDS_PER_MESSAGE);
    const result = await sendWebhook(webhookUrl, batch);
    if (!result.ok) return { ok: false, status: result.status, messagesSent };
    lastStatus = result.status;
    messagesSent += 1;
  }

  return { ok: true, status: lastStatus, messagesSent };
}

async function sendWebhook(
  webhookUrl: string,
  embeds: Record<string, unknown>[],
): Promise<{ ok: boolean; status: number }> {
  const res = await fetch(webhookUrl, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      embeds,
      username: "Polymarket Bot",
    }),
    signal: AbortSignal.timeout(15_000),
  });

  return { ok: res.ok, status: res.status };
}

function buildWhaleAlertEmbed(trade: WhaleTrade) {
  const rank = trade.rank ?? "?";
  const profileUrl = `${PROFILE_BASE}/${trade.wallet}`;
  const pnlLine = formatPnlLine(trade.pnl, rank, profileUrl);
  const actionLine = formatActionLine(trade);

  return {
    title: "🐳 Whale Alert",
    color: EMBED_COLOR,
    description: `${pnlLine}\n${actionLine}`,
    fields: [
      {
        name: "Price",
        value: formatPrice(trade.price),
        inline: true,
      },
      {
        name: "Transaction Size",
        value: formatShares(trade.size),
        inline: true,
      },
      {
        name: "Transaction Value",
        value: formatUsd(trade.notional),
        inline: true,
      },
      {
        name: "\u200b",
        value: "[Polymarket Alert](https://polymarket.com)",
        inline: false,
      },
    ],
    footer: {
      text: "Powered by Polymarket Whale Tracker",
    },
    timestamp: tradeIsoTimestamp(trade.timestamp),
  };
}

function formatPnlLine(pnl: number | null | undefined, rank: string | number, profileUrl: string): string {
  const pnlText = formatPnl(pnl);
  return `${pnlText} ([Rank #${rank}](${profileUrl}))`;
}

function formatPnl(pnl: number | null | undefined): string {
  if (pnl == null || !Number.isFinite(pnl)) return "**PnL unavailable**";
  const sign = pnl >= 0 ? "+" : "-";
  const amount = Math.abs(pnl).toLocaleString(undefined, { maximumFractionDigits: 0 });
  return `**${sign}$${amount} PnL**`;
}

function formatActionLine(trade: WhaleTrade): string {
  const verb = trade.side === "BUY" ? "Bought" : "Sold";
  const outcome = trade.outcome || "?";
  const market = trade.title || "?";
  return `**${verb} "${outcome}"** in ${market}`;
}

function formatPrice(price: number): string {
  return `${(price * 100).toFixed(1)}%`;
}

function formatShares(size: number): string {
  return `${size.toLocaleString(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })} shares`;
}

function formatUsd(value: number): string {
  return `$${value.toLocaleString(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

function tradeIsoTimestamp(raw: string): string {
  if (!raw) return new Date().toISOString();
  const asNum = Number(raw);
  if (Number.isFinite(asNum) && asNum > 0) {
    const ms = asNum > 1e12 ? asNum : asNum * 1000;
    return new Date(ms).toISOString();
  }
  const parsed = Date.parse(raw);
  if (!Number.isNaN(parsed)) return new Date(parsed).toISOString();
  return new Date().toISOString();
}
