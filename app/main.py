import asyncio
from contextlib import asynccontextmanager
from datetime import datetime
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
import pytz

from app.database import get_cache, init_db, set_cache
from app.services.flamengo import fetch_flamengo_data
from app.services.nba import fetch_nba_game_summary, fetch_today_nba_games
from app.services.news import fetch_news_digest

scheduler = AsyncIOScheduler(timezone="America/Sao_Paulo")


def now_brt_str() -> str:
    tz = pytz.timezone("America/Sao_Paulo")
    return datetime.now(tz).strftime("%Y-%m-%d %H:%M BRT")


async def sync_sports() -> None:
    stamp = now_brt_str()
    try:
        games = await fetch_today_nba_games()
        set_cache("nba_games", games, stamp)
    except Exception:
        pass
    try:
        fla = await fetch_flamengo_data()
        set_cache("flamengo", fla, stamp)
    except Exception:
        pass


async def sync_news() -> None:
    stamp = now_brt_str()
    try:
        news = await fetch_news_digest()
        set_cache("news", news, stamp)
    except Exception:
        pass


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    games, _ = get_cache("nba_games")
    news, _ = get_cache("news")
    fla, _ = get_cache("flamengo")
    if games is None or news is None or fla is None:
        asyncio.create_task(sync_sports())
        asyncio.create_task(sync_news())

    scheduler.add_job(sync_sports, "interval", minutes=30, id="sync_sports", replace_existing=True)
    scheduler.add_job(sync_news, "interval", minutes=60, id="sync_news", replace_existing=True)
    scheduler.start()
    yield
    scheduler.shutdown(wait=False)


app = FastAPI(title="Personal Daily Brief", lifespan=lifespan)
templates = Jinja2Templates(directory="app/templates")


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    games, games_updated = get_cache("nba_games")
    news, news_updated = get_cache("news")
    return templates.TemplateResponse(
        "index.html",
        {
            "request": request,
            "games": games or [],
            "games_updated": games_updated or "pending",
            "news": news or {},
            "news_updated": news_updated or "pending",
        },
    )


@app.get("/nba/game/{event_id}", response_class=HTMLResponse)
async def game_detail(request: Request, event_id: str):
    summary = await fetch_nba_game_summary(event_id)
    return templates.TemplateResponse(
        "game.html",
        {
            "request": request,
            "summary": summary,
        },
    )


@app.get("/flamengo", response_class=HTMLResponse)
async def flamengo_page(request: Request):
    fla, updated = get_cache("flamengo")
    fla = fla or {"upcoming_games": [], "arrivals_watch": [], "exits_watch": []}
    return templates.TemplateResponse(
        "flamengo.html",
        {
            "request": request,
            "fla": fla,
            "updated": updated or "pending",
        },
    )


@app.post("/refresh", response_class=HTMLResponse)
async def force_refresh(request: Request):
    await sync_sports()
    await sync_news()
    games, games_updated = get_cache("nba_games")
    news, news_updated = get_cache("news")
    return templates.TemplateResponse(
        "index.html",
        {
            "request": request,
            "games": games or [],
            "games_updated": games_updated or "pending",
            "news": news or {},
            "news_updated": news_updated or "pending",
        },
    )
