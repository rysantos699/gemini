from datetime import datetime
import feedparser
import httpx
import pytz

TRANSFER_KEYWORDS = (
    "sondagem",
    "negociação",
    "negociacao",
    "proposta",
    "renovação",
    "renovacao",
    "saída",
    "saida",
    "contratação",
    "contratacao",
    "interesse",
    "alvo",
    "reforço",
    "reforco",
    "mercado",
    "transfer",
    "loan",
    "bid",
)

RSS_SOURCES = [
    "https://ge.globo.com/rss/ge/times/flamengo/",
    "https://www.espn.com.br/espn/rss/futebol/news",
]


async def fetch_flamengo_data() -> dict:
    upcoming_games = []
    try:
        url = "https://site.api.espn.com/apis/site/v2/sports/soccer/bra.1/teams/819/schedule"
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            data = resp.json()

        sp_tz = pytz.timezone("America/Sao_Paulo")
        for ev in data.get("events", []):
            comp = (ev.get("competitions") or [{}])[0]
            status_state = comp.get("status", {}).get("type", {}).get("state", "")
            if status_state == "post":
                continue
            dt_utc = datetime.fromisoformat(ev["date"].replace("Z", "+00:00"))
            dt_sp = dt_utc.astimezone(sp_tz)
            competitors = comp.get("competitors", [])
            names = [c.get("team", {}).get("displayName", "") for c in competitors]
            matchup = " vs ".join(names) if len(names) == 2 else ev.get("name", "Flamengo match")
            upcoming_games.append(
                {
                    "name": matchup,
                    "competition": ev.get("season", {}).get("slug", "BRA.1").upper(),
                    "date_sp": dt_sp.strftime("%d %b %Y · %H:%M BRT"),
                    "venue": comp.get("venue", {}).get("fullName", "TBD"),
                }
            )
            if len(upcoming_games) >= 6:
                break
    except Exception:
        upcoming_games = []

    arrivals_watch = []
    exits_watch = []
    seen_titles = set()

    for feed_url in RSS_SOURCES:
        try:
            parsed = feedparser.parse(feed_url)
            for entry in parsed.entries[:25]:
                title = (entry.get("title") or "").strip()
                link = entry.get("link") or ""
                lower = f"{title} {entry.get('summary', '')}".lower()
                if "flamengo" not in lower and "ge.globo.com/rss/ge/times/flamengo" not in feed_url:
                    continue
                if not any(k in lower for k in TRANSFER_KEYWORDS):
                    continue
                if title in seen_titles:
                    continue
                seen_titles.add(title)

                item = {
                    "title": title,
                    "link": link,
                    "published": entry.get("published", ""),
                }
                if any(w in lower for w in ("saída", "saida", "venda", "empréstimo", "emprestimo", "exit", "depart")):
                    exits_watch.append(item)
                else:
                    arrivals_watch.append(item)
        except Exception:
            continue

    return {
        "upcoming_games": upcoming_games,
        "arrivals_watch": arrivals_watch[:8],
        "exits_watch": exits_watch[:8],
    }
