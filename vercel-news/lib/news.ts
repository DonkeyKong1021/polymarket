const RSS_FEEDS: Array<[string, string]> = [
  ["The Oracle", "https://news.polymarket.com/feed"],
  ["Polymarket", "https://polymarket.substack.com/feed"],
];

const HTTP_HEADERS = {
  Accept: "application/rss+xml, application/xml, text/xml, */*",
  "User-Agent": "PolymarketNewsBot/1.0 (RSS)",
};

export type NewsArticle = {
  title: string;
  link: string;
  date: string;
  publishedAt: Date | null;
  snippet: string;
  source: string;
};

export type NewsDigest = {
  articles: NewsArticle[];
  fetchedAt: string;
  usedFallback?: boolean;
};

function decodeXml(s: string): string {
  return s
    .replace(/&amp;/g, "&")
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">")
    .replace(/&quot;/g, '"')
    .replace(/&#39;/g, "'")
    .replace(/&nbsp;/g, " ");
}

function stripHtml(html: string, maxLen = 220): string {
  const text = decodeXml(html.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim());
  return text.length <= maxLen ? text : `${text.slice(0, maxLen - 1)}…`;
}

function parsePubDate(raw: string): Date | null {
  if (!raw) return null;
  const ts = Date.parse(raw);
  return Number.isNaN(ts) ? null : new Date(ts);
}

function parseRssItems(xml: string, source: string, limit: number): NewsArticle[] {
  const items: NewsArticle[] = [];
  const itemRegex = /<item>([\s\S]*?)<\/item>/gi;
  let match: RegExpExecArray | null;

  while ((match = itemRegex.exec(xml)) !== null && items.length < limit) {
    const block = match[1];
    const title = block.match(/<title><!\[CDATA\[(.*?)\]\]><\/title>|<title>(.*?)<\/title>/i);
    const link = block.match(/<link>(.*?)<\/link>/i);
    const pubDate = block.match(/<pubDate>(.*?)<\/pubDate>/i);
    const description = block.match(
      /<description><!\[CDATA\[([\s\S]*?)\]\]><\/description>|<description>([\s\S]*?)<\/description>/i,
    );

    const rawTitle = decodeXml((title?.[1] ?? title?.[2] ?? "").trim());
    const rawLink = (link?.[1] ?? "").trim();
    if (!rawTitle || !rawLink) continue;

    const rawDate = (pubDate?.[1] ?? "").trim();
    const rawDesc = description?.[1] ?? description?.[2] ?? "";

    items.push({
      title: rawTitle,
      link: rawLink,
      date: rawDate,
      publishedAt: parsePubDate(rawDate),
      snippet: stripHtml(rawDesc),
      source,
    });
  }

  return items;
}

async function fetchFeed(source: string, url: string, perFeedLimit: number): Promise<NewsArticle[]> {
  const res = await fetch(url, { headers: HTTP_HEADERS, signal: AbortSignal.timeout(20_000) });
  if (!res.ok) throw new Error(`${url} → ${res.status}`);
  const xml = await res.text();
  return parseRssItems(xml, source, perFeedLimit);
}

export async function buildNewsDigest(options: {
  maxArticles: number;
  maxAgeHours: number;
}): Promise<NewsDigest & { usedFallback: boolean }> {
  const perFeed = Math.ceil(options.maxArticles * 1.5);
  const all: NewsArticle[] = [];

  await Promise.all(
    RSS_FEEDS.map(async ([source, url]) => {
      try {
        all.push(...(await fetchFeed(source, url, perFeed)));
      } catch {
        /* skip broken feed */
      }
    }),
  );

  const dedupedAll = all
    .filter((item, idx, arr) => arr.findIndex((x) => x.link === item.link) === idx)
    .sort((a, b) => (b.publishedAt?.getTime() ?? 0) - (a.publishedAt?.getTime() ?? 0));

  const cutoff = Date.now() - options.maxAgeHours * 60 * 60 * 1000;
  const recent = dedupedAll.filter(
    (item) => !item.publishedAt || item.publishedAt.getTime() >= cutoff,
  );

  const articles = (recent.length ? recent : dedupedAll).slice(0, options.maxArticles);

  return {
    articles,
    fetchedAt: new Date().toISOString(),
    usedFallback: recent.length === 0 && articles.length > 0,
  };
}

export function formatRelativeTime(date: Date | null): string {
  if (!date) return "";
  const diffMs = Date.now() - date.getTime();
  const hours = Math.floor(diffMs / (1000 * 60 * 60));
  if (hours < 1) return "just now";
  if (hours < 24) return `${hours}h ago`;
  const days = Math.floor(hours / 24);
  return `${days}d ago`;
}
