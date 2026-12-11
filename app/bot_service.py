import asyncio
import logging
from datetime import date, datetime
from typing import Any

from app.ai_parser import AIQueryParser, is_relevant_message
from app.answer_builder import AnswerBuilder
from app.config import TZ
from app.normalizer import StationNormalizer
from app.query_engine import QueryEngine
from app.sheets import SheetsCache

logger = logging.getLogger("elektrichka-bot")


class BotService:
    """Barcha modullarni birlashtiruvchi markaziy mantiqiy qatlam."""

    def __init__(self, cache: SheetsCache) -> None:
        self.cache = cache
        self.paused: bool = False
        self.log_buffer: list[dict[str, Any]] = []
        self._rebuild_components()

    def _rebuild_components(self) -> None:
        """Kesh yangilanganda normalizer, parser va query engine'ni qayta quradi."""
        station_names = [b["asosiy_nom"] for b in self.cache.bekatlar]
        self.normalizer = StationNormalizer(self.cache.bekatlar)
        self.ai_parser = AIQueryParser(station_names)
        self.query_engine = QueryEngine(self.cache.jadval, self.cache.ozgarishlar)
        self.answer_builder = AnswerBuilder()

    def _canonical_station(self, raw_name: str | None) -> str | None:
        """AI qaytargan bekat nomini keshdagi aniq asosiy_nom ga moslaydi."""
        if not raw_name:
            return None
        cleaned = raw_name.strip()
        for b in self.cache.bekatlar:
            if b["asosiy_nom"].lower() == cleaned.lower():
                return b["asosiy_nom"]
        parsed = self.normalizer.parse_query(cleaned)
        if parsed["stations"]:
            return parsed["stations"][0]
        return cleaned

    def reload_all(self) -> list[dict[str, Any]]:
        """Google Sheets'ni qayta o'qiydi va holat='yangi' bo'lgan o'zgarishlarni qaytaradi."""
        self.cache.reload()
        self._rebuild_components()
        new_changes = [
            ch for ch in self.cache.ozgarishlar if ch.get("holat") == "yangi"
        ]
        return new_changes

    def get_status_text(self) -> str:
        """Admin /status buyrug'i uchun tizim holati."""
        now = datetime.now(TZ)
        upd = (
            self.cache.last_updated.strftime("%Y-%m-%d %H:%M:%S")
            if self.cache.last_updated
            else "yuklanmagan"
        )
        state = "⏸ PAUZA (to'xtatilgan)" if self.paused else "▶️ FAOL"
        return (
            f"📊 Bot holati: {state}\n"
            f"• Oxirgi yangilanish: {upd}\n"
            f"• Reyslar soni: {len(self.query_engine.trips)} ta\n"
            f"• Bekatlar soni: {len(self.cache.bekatlar)} ta\n"
            f"• Faol o'zgarishlar: {len(self.cache.ozgarishlar)} ta\n"
            f"• Buferdagi loglar: {len(self.log_buffer)} ta\n"
            f"• Joriy vaqt: {now.strftime('%H:%M')}"
        )

    def queue_log(
        self,
        user_id: int,
        username: str | None,
        question: str,
        intent: str,
        answer: str,
    ) -> None:
        """Savol-javobni xotira buferiga qo'shadi."""
        now = datetime.now(TZ)
        self.log_buffer.append(
            {
                "vaqt": now.strftime("%Y-%m-%d %H:%M:%S"),
                "user_id": str(user_id),
                "username": username or "",
                "savol": question,
                "intent": intent,
                "javob": answer[:500],
            }
        )

    def flush_logs(self) -> int:
        """To'plangan loglarni Google Sheets'dagi savollar_log varag'iga yozadi."""
        if not self.log_buffer:
            return 0
        batch = list(self.log_buffer)
        self.log_buffer.clear()
        try:
            if hasattr(self.cache, "append_question_logs"):
                self.cache.append_question_logs(batch)
        except Exception:
            self.log_buffer = batch + self.log_buffer
            return 0
        return len(batch)

    async def handle_group_message(
        self,
        text: str,
        user_id: int,
        username: str | None = None,
    ) -> str | None:
        """Guruh xabarini tekshiradi va kerak bo'lsa javob matnini qaytaradi."""
        if self.paused:
            return None

        # 1. Prefilter: poyezdga aloqasi bo'lmasa AI chaqirilmaydi
        if not is_relevant_message(text, self.normalizer):
            logger.info("Prefilter o'tkazmadi: %s", text)
            return None

        now = datetime.now(TZ)

        # 2. Gemini orqali savolni tahlil qilish (bloklamaslik uchun thread ichida)
        parsed = await asyncio.to_thread(self.ai_parser.parse, text, now)
        logger.info("AI natijasi (%s): %s", text, parsed)

        if not parsed.get("is_train_question"):
            return None

        intent = parsed.get("intent", "other")
        script = parsed.get("script", "latin")
        target_date_str = parsed.get("target_date") or now.strftime("%Y-%m-%d")
        try:
            target_d = date.fromisoformat(target_date_str)
        except ValueError:
            target_d = now.date()

        from_st = self._canonical_station(parsed.get("from_station"))
        to_st = self._canonical_station(parsed.get("to_station"))
        trip_no = parsed.get("trip_no")
        after_time = parsed.get("after_time")
        toshkent_unspec = bool(parsed.get("toshkent_unspecified", False))

        # 3. Intent bo'yicha QueryEngine + AnswerBuilder
        if intent == "where_does_it_go" and trip_no:
            info = self.query_engine.where_does_it_go(trip_no)
            answer = self.answer_builder.build_where_does_it_go_answer(
                info, trip_no, script=script, last_updated=self.cache.last_updated, current_dt=now
            )
        elif intent == "trip_status" and trip_no:
            info = self.query_engine.trip_info(trip_no, target_date=target_d)
            answer = self.answer_builder.build_trip_status_answer(
                info, trip_no, target_d, script=script, last_updated=self.cache.last_updated, current_dt=now
            )
        elif intent == "trip_info" and trip_no:
            info = self.query_engine.trip_info(trip_no, target_date=target_d)
            answer = self.answer_builder.build_trip_info_answer(
                info, trip_no, target_d, script=script, last_updated=self.cache.last_updated, current_dt=now
            )
        elif intent == "next_trains" and (from_st or to_st):
            res = self.query_engine.next_trains(
                from_station=from_st,
                to_station=to_st,
                target_date=target_d,
                after_time=after_time,
                toshkent_unspecified=toshkent_unspec,
            )
            answer = self.answer_builder.build_next_trains_answer(
                res, script=script, last_updated=self.cache.last_updated, current_dt=now
            )
        else:
            answer = self.answer_builder.build_clarification_answer(
                script=script, last_updated=self.cache.last_updated, current_dt=now
            )

        self.queue_log(user_id, username, text, intent, answer)
        return answer