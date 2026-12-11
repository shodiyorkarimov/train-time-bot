import re
from datetime import datetime
from typing import Any

import gspread

from app.config import (
    GOOGLE_CREDENTIALS_FILE,
    GOOGLE_SHEETS_ID,
    TZ,
    validate_sheets_config,
)

# Vaqt formati tekshiruvi: 00:00 dan 23:59 gacha (masalan 08:30)
TIME_PATTERN = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")

# Ruxsat etilgan qatnov_kunlari qiymatlari
VALID_DAY_WORDS = {"har kuni", "ish kunlari", "dam olish kunlari"}
DAY_NUMBERS_PATTERN = re.compile(r"^[1-7](,[1-7])*$")


def is_valid_time(value: str) -> bool:
    """Vaqt HH:MM (24 soatlik) formatida ekanini tekshiradi."""
    return bool(TIME_PATTERN.match(value))


def is_valid_days(value: str) -> bool:
    """qatnov_kunlari qiymati to'g'riligini tekshiradi."""
    v = value.strip().lower()
    return v in VALID_DAY_WORDS or bool(DAY_NUMBERS_PATTERN.match(v))


class SheetsCache:
    """Google Sheets ma'lumotlarini xotirada saqlovchi kesh."""

    def __init__(self) -> None:
        self.jadval: list[dict[str, Any]] = []
        self.bekatlar: list[dict[str, Any]] = []
        self.ozgarishlar: list[dict[str, Any]] = []
        self.errors: list[str] = []
        self.last_updated: datetime | None = None

    def reload(self) -> None:
        """Google Sheets'dan barcha varaqlarni qayta o'qiydi va tekshiradi."""
        validate_sheets_config()

        client = gspread.service_account(filename=GOOGLE_CREDENTIALS_FILE)
        spreadsheet = client.open_by_key(GOOGLE_SHEETS_ID)

        raw_bekatlar = spreadsheet.worksheet("bekatlar").get_all_records()
        raw_jadval = spreadsheet.worksheet("jadval").get_all_records()
        raw_ozgarishlar = spreadsheet.worksheet("ozgarishlar").get_all_records()

        self.errors = []
        self.bekatlar = self._parse_bekatlar(raw_bekatlar)
        known_stations = {b["asosiy_nom"] for b in self.bekatlar}
        self.jadval = self._parse_jadval(raw_jadval, known_stations)
        self.ozgarishlar = self._parse_ozgarishlar(raw_ozgarishlar)
        self.last_updated = datetime.now(TZ)

    def _parse_bekatlar(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        parsed: list[dict[str, Any]] = []
        for idx, row in enumerate(rows, start=2):  # 1-qator sarlavha
            asosiy_nom = str(row.get("asosiy_nom", "")).strip()
            rus_nomi = str(row.get("rus_nomi", "")).strip()
            aliaslar_raw = str(row.get("aliaslar", "")).strip()

            if not asosiy_nom:
                self.errors.append(f"[bekatlar, {idx}-qator] 'asosiy_nom' bo'sh.")
                continue

            aliaslar = [a.strip() for a in aliaslar_raw.split(",") if a.strip()]
            parsed.append(
                {
                    "asosiy_nom": asosiy_nom,
                    "rus_nomi": rus_nomi,
                    "aliaslar": aliaslar,
                }
            )
        return parsed

    def _parse_jadval(
        self, rows: list[dict[str, Any]], known_stations: set[str]
    ) -> list[dict[str, Any]]:
        parsed: list[dict[str, Any]] = []
        for idx, row in enumerate(rows, start=2):
            reys_no = str(row.get("reys_no", "")).strip()
            yonalish = str(row.get("yonalish", "")).strip()
            tartib_raw = str(row.get("tartib", "")).strip()
            bekat = str(row.get("bekat", "")).strip()
            kelish = str(row.get("kelish", "")).strip()
            jonash = str(row.get("jonash", "")).strip()
            qatnov_kunlari = str(row.get("qatnov_kunlari", "")).strip().lower()

            if not reys_no:
                self.errors.append(f"[jadval, {idx}-qator] 'reys_no' bo'sh.")
                continue

            if not tartib_raw.isdigit():
                self.errors.append(
                    f"[jadval, {idx}-qator] 'tartib' son bo'lishi kerak: '{tartib_raw}'."
                )
                continue

            if not bekat:
                self.errors.append(f"[jadval, {idx}-qator] 'bekat' bo'sh.")
                continue

            if bekat not in known_stations:
                self.errors.append(
                    f"[jadval, {idx}-qator] '{bekat}' bekati 'bekatlar' varag'ida topilmadi."
                )

            if kelish and not is_valid_time(kelish):
                self.errors.append(
                    f"[jadval, {idx}-qator] 'kelish' vaqti HH:MM emas: '{kelish}'."
                )

            if jonash and not is_valid_time(jonash):
                self.errors.append(
                    f"[jadval, {idx}-qator] 'jonash' vaqti HH:MM emas: '{jonash}'."
                )

            if not kelish and not jonash:
                self.errors.append(
                    f"[jadval, {idx}-qator] 'kelish' ham, 'jonash' ham bo'sh."
                )

            if not is_valid_days(qatnov_kunlari):
                self.errors.append(
                    f"[jadval, {idx}-qator] 'qatnov_kunlari' noto'g'ri: '{qatnov_kunlari}'."
                )

            parsed.append(
                {
                    "reys_no": reys_no,
                    "yonalish": yonalish,
                    "tartib": int(tartib_raw),
                    "bekat": bekat,
                    "kelish": kelish or None,
                    "jonash": jonash or None,
                    "qatnov_kunlari": qatnov_kunlari,
                }
            )
        return parsed

    def _parse_ozgarishlar(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        parsed: list[dict[str, Any]] = []
        valid_types = {"bekor", "kechikish", "yangi_vaqt", "tiklandi"}
        valid_statuses = {"yangi", "yuborildi", "yuborilmaydi"}

        for idx, row in enumerate(rows, start=2):
            reys_no = str(row.get("reys_no", "")).strip()
            sana = str(row.get("sana", "")).strip()
            tur = str(row.get("tur", "")).strip().lower()
            yangi_vaqt = str(row.get("yangi_vaqt", "")).strip()
            holat = str(row.get("holat", "")).strip().lower()

            if not reys_no or not sana:
                self.errors.append(
                    f"[ozgarishlar, {idx}-qator] 'sana' yoki 'reys_no' bo'sh."
                )
                continue

            if tur and tur not in valid_types:
                self.errors.append(
                    f"[ozgarishlar, {idx}-qator] 'tur' noto'g'ri: '{tur}'."
                )

            if yangi_vaqt and not is_valid_time(yangi_vaqt):
                self.errors.append(
                    f"[ozgarishlar, {idx}-qator] 'yangi_vaqt' HH:MM emas: '{yangi_vaqt}'."
                )

            if holat and holat not in valid_statuses:
                self.errors.append(
                    f"[ozgarishlar, {idx}-qator] 'holat' noto'g'ri: '{holat}'."
                )

            parsed.append(
                {
                    "id": str(row.get("id", "")).strip(),
                    "sana": sana,
                    "reys_no": reys_no,
                    "tur": tur,
                    "yangi_vaqt": yangi_vaqt or None,
                    "izoh": str(row.get("izoh", "")).strip(),
                    "manba": str(row.get("manba", "")).strip(),
                    "kanal_xabar_id": str(row.get("kanal_xabar_id", "")).strip(),
                    "holat": holat,
                    "yaratilgan": str(row.get("yaratilgan", "")).strip(),
                }
            )
        return parsed


# Butun ilova bo'ylab ishlatiladigan yagona kesh obyekti
cache = SheetsCache()


if __name__ == "__main__":
    print("Google Sheets'dan ma'lumotlar yuklanmoqda...")
    cache.reload()

    unique_trips = {row["reys_no"] for row in cache.jadval}
    print(f"Yuklandi ({cache.last_updated:%Y-%m-%d %H:%M:%S %Z}):")
    print(f"  - Reyslar soni: {len(unique_trips)} ({sorted(unique_trips)})")
    print(f"  - Jadval qatorlari: {len(cache.jadval)}")
    print(f"  - Bekatlar soni: {len(cache.bekatlar)}")
    print(f"  - O'zgarishlar soni: {len(cache.ozgarishlar)}")

    if cache.errors:
        print("\nTopilgan kiritish xatolari:")
        for err in cache.errors:
            print("  !", err)
    else:
        print("\nKiritish xatolari topilmadi — jadval toza!")