import asyncio
import logging
from contextlib import asynccontextmanager
from typing import Any

from aiogram import Bot, Dispatcher
from aiogram.types import Update
from fastapi import FastAPI, Header, HTTPException, Query, Request

from app.bot import setup_handlers
from app.bot_service import BotService
from app.config import (
    TELEGRAM_BOT_TOKEN,
    TICK_SECRET,
    WEBHOOK_SECRET,
    WEBHOOK_URL,
)
from app.sheets import SheetsCache

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("elektrichka-web")

bot = Bot(token=TELEGRAM_BOT_TOKEN)
dp = Dispatcher()
cache = SheetsCache()
service: BotService | None = None
_tick_lock = asyncio.Lock()


@asynccontextmanager
async def lifespan(app: FastAPI):
    global service
    logger.info("Google Sheets'dan boshlang'ich ma'lumotlar yuklanmoqda...")
    await asyncio.to_thread(cache.reload)
    service = BotService(cache)
    setup_handlers(dp, service, bot)
    logger.info(
        "Kesh tayyor: %d ta reys, %d ta bekat.",
        len(service.query_engine.trips),
        len(cache.bekatlar),
    )

    if WEBHOOK_URL:
        target_webhook = f"{WEBHOOK_URL}/webhook"
        await bot.set_webhook(
            url=target_webhook,
            secret_token=WEBHOOK_SECRET,
            drop_pending_updates=True,
        )
        logger.info("Telegram webhook o'rnatildi: %s", target_webhook)
    else:
        logger.warning("WEBHOOK_URL bo'sh — webhook avtomatik o'rnatilmadi.")

    yield

    if service:
        flushed = await asyncio.to_thread(service.flush_logs)
        logger.info("Server to'xtashidan oldin %d ta log saqlandi.", flushed)
    await bot.session.close()


app = FastAPI(title="Elektrichka Navbatchi Bot", lifespan=lifespan)


@app.get("/health")
async def health_check() -> dict[str, Any]:
    return {
        "status": "ok",
        "trips": len(service.query_engine.trips) if service else 0,
        "paused": service.paused if service else False,
    }


@app.post("/webhook")
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
) -> dict[str, bool]:
    if WEBHOOK_SECRET and x_telegram_bot_api_secret_token != WEBHOOK_SECRET:
        raise HTTPException(status_code=403, detail="Invalid secret token")

    data = await request.json()
    update = Update.model_validate(data, context={"bot": bot})
    await dp.feed_update(bot, update)
    return {"ok": True}


@app.get("/tick")
@app.post("/tick")
async def periodic_tick(
    secret: str | None = Query(default=None),
    x_tick_secret: str | None = Header(default=None),
) -> dict[str, Any]:
    provided = secret or x_tick_secret
    if TICK_SECRET and provided != TICK_SECRET:
        raise HTTPException(status_code=403, detail="Invalid tick secret")

    if _tick_lock.locked():
        return {"status": "skipped", "reason": "tick already running"}

    async with _tick_lock:
        if not service:
            raise HTTPException(status_code=503, detail="Service not initialized")

        new_changes = await asyncio.to_thread(service.reload_all)
        flushed = await asyncio.to_thread(service.flush_logs)
        logger.info(
            "/tick bajarildi: yangi o'zgarishlar=%d, saqlangan loglar=%d",
            len(new_changes),
            flushed,
        )
        return {
            "status": "ok",
            "new_changes": len(new_changes),
            "flushed_logs": flushed,
        }