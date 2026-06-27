const DATA_API = "https://data-api.polymarket.com";

export type WhaleTrade = {
  title: string;
  outcome: string;
  side: string;
  price: number;
  size: number;
  notional: number;
  timestamp: string;
  wallet: string;
  username: string;
  rank: string;
  pnl: number | null;
  impact: "high" | "medium" | "low";
};

export type NewsItem = {
  title: string;
  link: string;
  date: string;
  source: string;
};

export type DigestStats = {
  tradeCount: number;
  buyCount: number;
  sellCount: number;
  totalNotional: number;
  highImpact: number;
};

export type DigestResult = {
  trades: WhaleTrade[];
  news: NewsItem[];
  stats: DigestStats;
};

type LeaderEntry = {
  proxyWallet?: string;
  userName?: string;
  rank?: string | number;
  pnl?: number;
};

type RawTrade = {
  title?: string;
  market?: string;
  outcome?: string;
  side?: string;
  price?: number | string;
  size?: number | string;
  timestamp?: string;
};

const RSS_FEEDS: Array<[string, string]> = [
  ["The Oracle", "https://news.polymarket.com/feed"],
  ["Polymarket", "https://polymarket.substack.com/feed"],
];

function impactFromNotional(notional: number): WhaleTrade["impact"] {
  if (notional >= 5000) return "high";
  if (notional >= 500) return "medium";
  return "low";
}

async function fetchJson<T>(url: string, params?: Record<string, string | number>): Promise<T> {
  const u = new URL(url);
  if (params) {
    for (const [k, v] of Object.entries(params)) u.searchParams.set(k, String(v));
  }
  const res = await fetch(u.toString(), {
    headers: { Accept: "application/json" },
    signal: AbortSignal.timeout(25_000),
  });
  if (!res.ok) throw new Error(`${url} → ${res.status}`);
  return res.json() as Promise<T>;
}

async function fetchLeaderboard(limit: number): Promise<LeaderEntry[]> {
  return fetchJson<LeaderEntry[]>(`${DATA_API}/v1/leaderboard`, {
    category: "OVERALL",
    timePeriod: "WEEK",
    orderBy: "PNL",
    limit,
    offset: 0,
  });
}

async function fetchUserTrades(user: string, limit: number): Promise<RawTrade[]> {
  try {
    const rows = await fetchJson<RawTrade[]>(`${DATA_API}/trades`, { user, limit });
    return Array.isArray(rows) ? rows : [];
  } catch {
    return [];
  }
}

function parseRssItems(xml: string, source: string, maxItems: number): NewsItem[] {
  const items: NewsItem[] = [];
  const itemRegex = /<item>([\s\S]*?)<\/item>/gi;
  let match: RegExpExecArray | null;

  while ((match = itemRegex.exec(xml)) !== null && items.length < maxItems) {
    const block = match[1];
    const title = block.match(/<title><!\[CDATA\[(.*?)\]\]><\/title>|<title>(.*?)<\/title>/i);
    const link = block.match(/<link>(.*?)<\/link>/i);
    const pubDate = block.match(/<pubDate>(.*?)<\/pubDate>/i);
    const rawTitle = (title?.[1] ?? title?.[2] ?? "").trim();
    const rawLink = (link?.[1] ?? "").trim();
    if (!rawTitle || !rawLink) continue;
    items.push({
      title: decodeXml(rawTitle),
      link: rawLink,
      date: (pubDate?.[1] ?? "").trim(),
      source,
    });
  }
  return items;
}

function decodeXml(s: string): string {
  return s
    .replace(/&amp;/g, "&")
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">")
    .replace(/&quot;/g, '"')
    .replace(/&#39;/g, "'");
}

async function fetchNews(maxNews: number): Promise<NewsItem[]> {
  const all: NewsItem[] = [];
  const perFeed = Math.ceil(maxNews / RSS_FEEDS.length);

  await Promise.all(
    RSS_FEEDS.map(async ([source, url]) => {
      try {
        const res = await fetch(url, { signal: AbortSignal.timeout(15_000) });
        if (!res.ok) return;
        const xml = await res.text();
        all.push(...parseRssItems(xml, source, perFeed));
      } catch {
        /* skip failed feed */
      }
    }),
  );

  return all
    .filter((item, idx, arr) => arr.findIndex((x) => x.link === item.link) === idx)
    .slice(0, maxNews);
}

export async function buildDigest(options: {
  topWhales: number;
  tradesPerWhale: number;
  maxTrades: number;
  minNotional: number;
  maxNews: number;
  includeWhales: boolean;
  includeNews: boolean;
}): Promise<DigestResult> {
  const trades: WhaleTrade[] = [];
  let news: NewsItem[] = [];

  if (options.includeWhales) {
    const leaders = await fetchLeaderboard(options.topWhales);
    const walletMeta = new Map(
      leaders
        .filter((e) => e.proxyWallet)
        .map((e) => [
          e.proxyWallet as string,
          {
            username: e.userName || "Anonymous",
            rank: String(e.rank ?? "?"),
            pnl: typeof e.pnl === "number" ? e.pnl : null,
          },
        ]),
    );

    const batches = await Promise.all(
      [...walletMeta.entries()].map(async ([wallet, meta]) => {
        const raw = await fetchUserTrades(wallet, options.tradesPerWhale);
        return raw.map((t) => {
          const price = Number(t.price ?? 0);
          const size = Number(t.size ?? 0);
          const notional = price * size;
          return {
            title: t.title || t.market || "?",
            outcome: t.outcome || "?",
            side: (t.side || "?").toUpperCase(),
            price,
            size,
            notional: Math.round(notional * 100) / 100,
            timestamp: String(t.timestamp ?? ""),
            wallet,
            username: meta.username,
            rank: meta.rank,
            pnl: meta.pnl,
            impact: impactFromNotional(notional),
          } satisfies WhaleTrade;
        });
      }),
    );

    for (const batch of batches) trades.push(...batch);

    trades.sort((a, b) => String(b.timestamp || "").localeCompare(String(a.timestamp || "")));
  }

  const filtered = trades.filter((t) => t.notional >= options.minNotional);
  const topTrades = filtered.slice(0, options.maxTrades);

  if (options.includeNews) {
    news = await fetchNews(options.maxNews);
  }

  const stats: DigestStats = {
    tradeCount: filtered.length,
    buyCount: filtered.filter((t) => t.side === "BUY").length,
    sellCount: filtered.filter((t) => t.side === "SELL").length,
    totalNotional: Math.round(filtered.reduce((s, t) => s + t.notional, 0)),
    highImpact: filtered.filter((t) => t.impact === "high").length,
  };

  return { trades: topTrades, news, stats };
}

export function formatPlainDigest(result: DigestResult, includeWhales: boolean, includeNews: boolean): string {
  const lines: string[] = ["**Polymarket Hourly Digest**", ""];

  if (includeWhales) {
    lines.push(
      `**Whale activity** — ${result.stats.tradeCount} trades ≥ threshold | ` +
        `$${result.stats.totalNotional.toLocaleString()} volume | ` +
        `${result.stats.buyCount} buys / ${result.stats.sellCount} sells | ` +
        `${result.stats.highImpact} high-impact`,
      "",
    );

    if (!result.trades.length) {
      lines.push("_No qualifying whale trades this hour._", "");
    } else {
      for (const t of result.trades) {
        const sideEmoji = t.side === "BUY" ? "🟢" : "🔴";
        const impact = t.impact === "high" ? " 🔥" : "";
        lines.push(
          `${sideEmoji} **${t.side}** $${t.notional.toLocaleString()} — ${truncate(t.title, 80)}${impact}`,
          `   ${t.username} · ${t.outcome} @ $${t.price.toFixed(2)}`,
        );
      }
      lines.push("");
    }
  }

  if (includeNews) {
    lines.push("**Latest news**", "");
    if (!result.news.length) {
      lines.push("_No news items fetched._");
    } else {
      for (const n of result.news) {
        lines.push(`• [${truncate(n.title, 100)}](${n.link}) _(${n.source})_`);
      }
    }
  }

  return lines.join("\n").slice(0, 1900);
}

function truncate(s: string, max: number): string {
  return s.length <= max ? s : `${s.slice(0, max - 1)}…`;
}
