import asyncio
import logging

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command
from aiogram.types import Message

from app.answer_builder import format_status_badge
from app.bot_service import BotService
from app.config import ADMIN_TELEGRAM_ID, TARGET_GROUP_ID, TELEGRAM_BOT_TOKEN
from app.sheets import SheetsCache

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("elektrichka-bot")

router = Router()


def is_admin(message: Message) -> bool:
    return bool(message.from_user and message.from_user.id == ADMIN_TELEGRAM_ID)


async def periodic_log_flusher(service: BotService, interval_sec: int = 180) -> None:
    """Har 3 daqiqada to'plangan savol-javob loglarini Google Sheets'ga yozadi."""
    while True:
        await asyncio.sleep(interval_sec)
        count = await asyncio.to_thread(service.flush_logs)
        if count:
            logger.info("savollar_log varag'iga %s ta yozuv qo'shildi.", count)


def setup_handlers(dp: Dispatcher, service: BotService, bot: Bot) -> None:
    @router.message(Command("start"))
    async def cmd_start(message: Message) -> None:
        if message.chat.type == "private":
            await message.answer(
                "Assalomu alaykum! Men @elektrichkadagilar guruhi uchun elektrichka jadvali botiman.\n"
                "Savolingizni guruhda yoki shu yerda yozishingiz mumkin (masalan: 'Xovosdan Toshkent janubiyga nechida ketadi?')."
            )

    @router.message(Command("status"))
    async def cmd_status(message: Message) -> None:
        if not is_admin(message):
            return
        await message.reply(service.get_status_text())

    @router.message(Command("pause"))
    async def cmd_pause(message: Message) -> None:
        if not is_admin(message):
            return
        service.paused = True
        await message.reply("⏸ Bot vaqtincha to'xtatildi (pauza). Yoqish uchun: /resume")

    @router.message(Command("resume"))
    async def cmd_resume(message: Message) -> None:
        if not is_admin(message):
            return
        service.paused = False
        await message.reply("▶️ Bot qayta faollashtirildi.")

    @router.message(Command("yangila"))
    async def cmd_yangila(message: Message) -> None:
        if not is_admin(message):
            return

        await message.reply("🔄 Google Sheets'dan jadval yangilanmoqda...")
        try:
            new_changes = await asyncio.to_thread(service.reload_all)
        except Exception as exc:
            logger.exception("Sheets yangilashda xato:")
            await message.reply(f"❌ Yangilashda xato yuz berdi:\n{exc}")
            return

        sent_rows: list[int] = []
        if new_changes and TARGET_GROUP_ID:
            for ch in new_changes:
                tur = ch.get("tur", "")
                if tur not in {"bekor", "kechikish", "yangi_vaqt", "tiklandi"}:
                    continue
                badge = format_status_badge(
                    {
                        "status": tur,
                        "yangi_vaqt": ch.get("yangi_vaqt"),
                        "izoh": ch.get("izoh"),
                    }
                )
                alert_text = (
                    f"📢 Diqqat, yo'lovchilar! ({ch.get('sana')})\n"
                    f"🚆 {ch.get('reys_no')}-reys: {badge}"
                )
                try:
                    await bot.send_message(
                        chat_id=TARGET_GROUP_ID,
                        text=alert_text,
                        parse_mode="HTML",
                    )
                    if ch.get("row_num"):
                        sent_rows.append(int(ch["row_num"]))
                except Exception:
                    logger.exception("Guruhga o'zgarish xabarini yuborishda xato:")

        if sent_rows:
            await asyncio.to_thread(service.cache.mark_changes_sent, sent_rows)
            await asyncio.to_thread(service.reload_all)

        await message.reply(
            f"✅ Jadval muvaffaqiyatli yangilandi!\n"
            f"• Reyslar: {len(service.query_engine.trips)} ta\n"
            f"• Guruhga yuborilgan yangi o'zgarishlar: {len(sent_rows)} ta"
        )

    @router.message(Command("elon"))
    @router.message(F.photo, F.caption.startswith("/elon"))
    async def cmd_elon(message: Message) -> None:
        if not is_admin(message):
            return

        photo_id = message.photo[-1].file_id if message.photo else None
        # html_text barcha bold, italic, link va boshqa formatlashlarni HTML ko'rinishida saqlaydi
        raw_html = message.html_text or ""
        text = raw_html.replace("/elon", "", 1).strip()

        if not text and not photo_id:
            await message.reply("Foydalanish: /elon <xabar matni> (yoki rasm bilan)")
            return

        # 1. Guruhga yuborish
        sent_group = False
        if TARGET_GROUP_ID:
            try:
                if photo_id:
                    await bot.send_photo(
                        chat_id=TARGET_GROUP_ID,
                        photo=photo_id,
                        caption=text or None,
                        parse_mode="HTML",
                    )
                else:
                    await bot.send_message(
                        chat_id=TARGET_GROUP_ID,
                        text=text,
                        parse_mode="HTML",
                    )
                sent_group = True
            except Exception as exc:
                logger.exception("Guruhga e'lon yuborishda xato:")
                await message.reply(f"Guruhga yuborishda xato: {exc}")

        # 2. Userlarga yuborish (savollar_log dagi noyob user_id lar)
        user_ids = await asyncio.to_thread(service.cache.get_all_user_ids)
        ok, fail = 0, 0
        for uid in user_ids:
            if uid == TARGET_GROUP_ID or uid == ADMIN_TELEGRAM_ID:
                continue
            try:
                if photo_id:
                    await bot.send_photo(
                        chat_id=uid,
                        photo=photo_id,
                        caption=text or None,
                        parse_mode="HTML",
                    )
                else:
                    await bot.send_message(
                        chat_id=uid,
                        text=text,
                        parse_mode="HTML",
                    )
                ok += 1
                await asyncio.sleep(0.05)  # Telegram flood limitdan saqlanish
            except Exception:
                fail += 1

        await message.reply(
            f"✅ E'lon yuborildi!\n"
            f"• Guruh: {'yuborildi' if sent_group else 'yuborilmadi'}\n"
            f"• Userlar: {ok} ta yetkazildi, {fail} ta xato"
        )

    @router.message(F.text)
    async def handle_text(message: Message) -> None:
        if not message.text or message.text.startswith("/"):
            return
        if message.from_user and message.from_user.is_bot:
            return

        if message.chat.type in {"group", "supergroup"}:
            if TARGET_GROUP_ID and message.chat.id != TARGET_GROUP_ID:
                return
        elif message.chat.type != "private":
            return

        try:
            answer = await service.handle_group_message(
                text=message.text,
                user_id=message.from_user.id if message.from_user else 0,
                username=message.from_user.username if message.from_user else None,
            )
            if answer:
                await message.reply(answer, parse_mode="HTML")
        except Exception:
            logger.exception("Xabarni qayta ishlashda xato:")

    if router.parent_router is None:
        dp.include_router(router)


async def main() -> None:
    if not TELEGRAM_BOT_TOKEN:
        raise ValueError(".env faylida TELEGRAM_BOT_TOKEN ko'rsatilmagan!")

    logger.info("Google Sheets'dan ma'lumotlar yuklanmoqda...")
    cache = SheetsCache()
    cache.reload()

    service = BotService(cache)
    logger.info(
        "Kesh tayyor: %s ta reys, %s ta bekat.",
        len(service.query_engine.trips),
        len(cache.bekatlar),
    )

    bot = Bot(token=TELEGRAM_BOT_TOKEN)
    dp = Dispatcher()
    setup_handlers(dp, service, bot)

    flusher_task = asyncio.create_task(periodic_log_flusher(service))
    try:
        logger.info("Bot polling rejimida ishga tushdi. To'xtatish uchun: Ctrl+C")
        await dp.start_polling(bot)
    finally:
        flusher_task.cancel()
        await asyncio.to_thread(service.flush_logs)
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())