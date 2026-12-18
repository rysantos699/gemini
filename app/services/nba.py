from datetime import datetime
import httpx
import pytz

ARENA_TZ_MAP = {
    "CA": "America/Los_Angeles",
    "OR": "America/Los_Angeles",
    "WA": "America/Los_Angeles",
    "NV": "America/Los_Angeles",
    "AZ": "America/Phoenix",
    "CO": "America/Denver",
    "UT": "America/Denver",
    "TX": "America/Chicago",
    "IL": "America/Chicago",
    "MN": "America/Chicago",
    "WI": "America/Chicago",
    "LA": "America/Chicago",
    "TN": "America/Chicago",
    "OK": "America/Chicago",
}

RIVALRIES = {
    frozenset(["LAL", "BOS"]),
    frozenset(["LAL", "LAC"]),
    frozenset(["NYK", "BKN"]),
    frozenset(["BOS", "MIA"]),
    frozenset(["GSW", "LAL"]),
    frozenset(["DEN", "LAL"]),
    frozenset(["PHI", "BOS"]),
    frozenset(["MIL", "BOS"]),
}


def parse_record(record_str: str) -> float:
    try:
        w, l = map(int, record_str.split("-")[:2])
        return w / (w + l) if (w + l) > 0 else 0.5
    except Exception:
        return 0.5


def calculate_hype_score(
    home_pct: float,
    away_pct: float,
    home_abbr: str,
    away_abbr: str,
    is_national_tv: bool,
) -> float:
    score = 0.0
    avg_pct = (home_pct + away_pct) / 2
    score += min(avg_pct * 4.5, 3.5)

    diff = abs(home_pct - away_pct)
    score += max(0.0, 2.5 - (diff * 5))

    if frozenset([home_abbr, away_abbr]) in RIVALRIES:
        score += 2.0

    if is_national_tv:
        score += 2.0

    return round(min(score, 10.0), 1)


async def fetch_today_nba_games() -> list[dict]:
    url = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard"
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        data = resp.json()

    sp_tz = pytz.timezone("America/Sao_Paulo")
    games = []

    for event in data.get("events", []):
        comp = event["competitions"][0]
        competitors = comp["competitors"]
        home = next(c for c in competitors if c["homeAway"] == "home")
        away = next(c for c in competitors if c["homeAway"] == "away")

        dt_utc = datetime.fromisoformat(event["date"].replace("Z", "+00:00"))
        dt_sp = dt_utc.astimezone(sp_tz)

        venue = comp.get("venue", {})
        state = venue.get("address", {}).get("state", "")
        local_tz_name = ARENA_TZ_MAP.get(state, "America/New_York")
        local_tz = pytz.timezone(local_tz_name)
        dt_local = dt_utc.astimezone(local_tz)

        broadcasts = comp.get("broadcasts", [])
        national_nets = []
        for b in broadcasts:
            if b.get("market") == "national":
                national_nets.extend(b.get("names", []))
        is_national = len(national_nets) > 0

        home_rec = (home.get("records") or [{}])[0].get("summary", "0-0")
        away_rec = (away.get("records") or [{}])[0].get("summary", "0-0")
        home_pct = parse_record(home_rec)
        away_pct = parse_record(away_rec)

        home_abbr = home["team"]["abbreviation"]
        away_abbr = away["team"]["abbreviation"]
        hype_score = calculate_hype_score(home_pct, away_pct, home_abbr, away_abbr, is_national)

        games.append(
            {
                "id": event["id"],
                "name": f"{away['team']['displayName']} @ {home['team']['displayName']}",
                "home_team": home["team"]["displayName"],
                "away_team": away["team"]["displayName"],
                "home_abbr": home_abbr,
                "away_abbr": away_abbr,
                "home_record": home_rec,
                "away_record": away_rec,
                "home_score": home.get("score", "0"),
                "away_score": away.get("score", "0"),
                "status": event["status"]["type"]["shortDetail"],
                "sort_ts": dt_utc.timestamp(),
                "time_sp": dt_sp.strftime("%H:%M BRT"),
                "time_local": f"{dt_local.strftime('%H:%M')} {dt_local.tzname()}",
                "venue": venue.get("fullName", "TBD"),
                "national_tv": ", ".join(sorted(set(national_nets))) if national_nets else None,
                "hype_score": hype_score,
                "is_featured": False,
            }
        )

    games_by_hype = sorted(games, key=lambda x: x["hype_score"], reverse=True)
    featured_count = 0
    for g in games_by_hype:
        if featured_count < 2 and g["hype_score"] >= 6.5:
            g["is_featured"] = True
            featured_count += 1

    return sorted(games_by_hype, key=lambda x: x["sort_ts"])


async def fetch_nba_game_summary(event_id: str) -> dict:
    url = f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event={event_id}"
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        data = resp.json()

    header = data.get("header", {})
    comp = (header.get("competitions") or [{}])[0]
    competitors = comp.get("competitors", [])

    teams_info = []
    for c in competitors:
        t = c.get("team", {})
        rec = c.get("record")
        rec_str = rec[0].get("displayValue", "") if isinstance(rec, list) and rec else (rec or "")
        teams_info.append(
            {
                "name": t.get("displayName", ""),
                "abbr": t.get("abbreviation", ""),
                "homeAway": c.get("homeAway", ""),
                "score": c.get("score", "0"),
                "record": rec_str,
            }
        )

    injuries_by_team = []
    for team_inj in data.get("injuries", []):
        team_name = team_inj.get("team", {}).get("displayName", "Team")
        players = []
        for item in team_inj.get("injuries", []):
            athlete = item.get("athlete", {}).get("displayName", "Unknown")
            status = item.get("status", "Questionable")
            detail = item.get("longComment") or item.get("shortComment") or item.get("type", {}).get("description", "")
            players.append({"name": athlete, "status": status, "detail": detail})
        injuries_by_team.append({"team": team_name, "players": players})

    starters_by_team = []
    for box_team in (data.get("boxscore") or {}).get("players", []):
        team_name = box_team.get("team", {}).get("displayName", "Team")
        starters = []
        for stat_group in box_team.get("statistics", []):
            for athlete_row in stat_group.get("athletes", []):
                if athlete_row.get("starter"):
                    starters.append(athlete_row.get("athlete", {}).get("displayName", ""))
        starters_by_team.append({"team": team_name, "starters": starters[:5]})

    return {
        "event_id": event_id,
        "status": comp.get("status", {}).get("type", {}).get("shortDetail", ""),
        "teams": teams_info,
        "injuries": injuries_by_team,
        "starters": starters_by_team,
    }
