import feedparser

FEEDS = {
    "Tech & SRE": [
        "https://hnrss.org/frontpage?points=100",
        "https://thenewstack.io/feed/",
        "https://blog.cloudflare.com/rss/",
        "https://www.cncf.io/feed/",
    ],
    "AI": [
        "https://simonwillison.net/atom/everything/",
        "https://huggingface.co/blog/feed.xml",
        "https://techcrunch.com/category/artificial-intelligence/feed/",
    ],
    "US & World Politics": [
        "https://feeds.bbci.co.uk/news/world/us_and_canada/rss.xml",
        "https://feeds.bbci.co.uk/news/world/rss.xml",
        "https://rss.politico.com/politics-news.xml",
    ],
}


async def fetch_news_digest() -> dict[str, list[dict]]:
    digest: dict[str, list[dict]] = {}

    for category, urls in FEEDS.items():
        items = []
        seen = set()
        for url in urls:
            try:
                parsed = feedparser.parse(url)
                source = parsed.feed.get("title", url)
                for entry in parsed.entries[:10]:
                    title = (entry.get("title") or "").strip()
                    link = entry.get("link") or ""
                    if not title or title in seen:
                        continue
                    seen.add(title)
                    items.append(
                        {
                            "title": title,
                            "link": link,
                            "source": source,
                            "published": entry.get("published", ""),
                        }
                    )
            except Exception:
                continue
        digest[category] = items[:7]

    return digest
