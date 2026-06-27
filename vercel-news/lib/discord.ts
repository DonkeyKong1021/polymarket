import type { NewsArticle, NewsDigest } from "./news.js";

const EMBED_COLOR = 0x5865f2;
const MAX_EMBEDS_PER_MESSAGE = 10;

function formatRelativeTime(date: Date | null): string {
  if (!date) return "";
  const diffMs = Date.now() - date.getTime();
  const hours = Math.floor(diffMs / (1000 * 60 * 60));
  if (hours < 1) return "just now";
  if (hours < 24) return `${hours}h ago`;
  const days = Math.floor(hours / 24);
  return `${days}d ago`;
}

export type SendResult = {
  ok: boolean;
  status: number;
  messagesSent: number;
};

export async function sendNewsAlerts(webhookUrl: string, digest: NewsDigest): Promise<SendResult> {
  if (!digest.articles.length) {
    const result = await sendWebhook(webhookUrl, [buildEmptyEmbed()]);
    return { ok: result.ok, status: result.status, messagesSent: result.ok ? 1 : 0 };
  }

  const embeds = [
    buildHeaderEmbed(digest),
    ...digest.articles.slice(0, MAX_EMBEDS_PER_MESSAGE - 1).map(buildArticleEmbed),
  ];

  const result = await sendWebhook(webhookUrl, embeds);
  return { ok: result.ok, status: result.status, messagesSent: result.ok ? 1 : 0 };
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
      username: "Polymarket News",
    }),
    signal: AbortSignal.timeout(15_000),
  });

  return { ok: res.ok, status: res.status };
}

function buildHeaderEmbed(digest: NewsDigest) {
  const count = digest.articles.length;
  const windowText = digest.usedFallback
    ? "Latest stories (nothing new in the last 24h)"
    : `**${count}** stor${count === 1 ? "y" : "ies"} from the last 24 hours.`;

  return {
    title: "📰 Polymarket Daily News",
    color: EMBED_COLOR,
    description: windowText,
    footer: { text: "Powered by Polymarket Whale Tracker" },
    timestamp: digest.fetchedAt,
  };
}

function buildArticleEmbed(article: NewsArticle) {
  const when = formatRelativeTime(article.publishedAt);
  const lines = [`**[${article.title}](${article.link})**`];
  if (article.snippet) lines.push(article.snippet);
  if (when) lines.push(`_${when} · ${article.source}_`);

  return {
    color: EMBED_COLOR,
    description: lines.join("\n\n").slice(0, 4096),
    footer: { text: "Polymarket News Alert" },
    timestamp: article.publishedAt?.toISOString() ?? undefined,
  };
}

function buildEmptyEmbed() {
  return {
    title: "📰 Polymarket Daily News",
    color: EMBED_COLOR,
    description: "_No new articles in the last 24 hours._",
    footer: { text: "Powered by Polymarket Whale Tracker" },
    timestamp: new Date().toISOString(),
  };
}
