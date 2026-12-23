import json
import re
from datetime import datetime
from typing import Any

import gspread
from google.oauth2.service_account import Credentials

from app.config import (
    GOOGLE_SERVICE_ACCOUNT_FILE,
    GOOGLE_SERVICE_ACCOUNT_JSON,
    SPREADSHEET_ID,
    TZ,
)

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def _normalize_time(val: Any) -> str | None:
    s = str(val or "").strip()
    if not s:
        return None
    if re.match(r"^\d:[0-5]\d$", s):
        s = "0" + s
    return s


class SheetsCache:
    """Google Sheets jadvalini xotirada saqlovchi va yangilovchi kesh."""

    def __init__(self) -> None:
        self.client = self._authorize()
        self.spreadsheet = self.client.open_by_key(SPREADSHEET_ID)
        self.bekatlar: list[dict[str, Any]] = []
        self.jadval: list[dict[str, Any]] = []
        self.ozgarishlar: list[dict[str, Any]] = []
        self.last_updated: datetime | None = None

    def _authorize(self) -> gspread.Client:
        if GOOGLE_SERVICE_ACCOUNT_JSON:
            info = json.loads(GOOGLE_SERVICE_ACCOUNT_JSON)
            creds = Credentials.from_service_account_info(info, scopes=SCOPES)
        else:
            creds = Credentials.from_service_account_file(
                GOOGLE_SERVICE_ACCOUNT_FILE, scopes=SCOPES
            )
        return gspread.authorize(creds)

    def reload(self) -> None:
        """Barcha asosiy varaqlarni Google Sheets'dan qayta yuklaydi va tekshiradi."""
        bekatlar_raw = self.spreadsheet.worksheet("bekatlar").get_all_records()
        jadval_raw = self.spreadsheet.worksheet("jadval").get_all_records()
        ozgarishlar_raw = self.spreadsheet.worksheet("ozgarishlar").get_all_records()

        parsed_bekatlar: list[dict[str, Any]] = []
        valid_stations: set[str] = set()

        for idx, row in enumerate(bekatlar_raw, start=2):
            main_name = str(row.get("asosiy_nom", "")).strip()
            if not main_name:
                continue
            valid_stations.add(main_name)
            aliases = [
                a.strip()
                for a in str(row.get("aliaslar", "")).split(",")
                if a.strip()
            ]
            parsed_bekatlar.append(
                {
                    "asosiy_nom": main_name,
                    "rus_nomi": str(row.get("rus_nomi", "")).strip(),
                    "aliaslar": aliases,
                }
            )

        parsed_jadval: list[dict[str, Any]] = []
        for idx, row in enumerate(jadval_raw, start=2):
            reys_no = str(row.get("reys_no", "")).strip()
            if not reys_no:
                raise ValueError(f"jadval varag'i {idx}-qatorda 'reys_no' bo'sh!")

            bekat = str(row.get("bekat", "")).strip()
            if valid_stations and bekat not in valid_stations:
                raise ValueError(
                    f"jadval varag'i {idx}-qatorda '{bekat}' bekati 'bekatlar' varag'ida topilmadi!"
                )

            kelish = _normalize_time(row.get("kelish"))
            jonash = _normalize_time(row.get("jonash"))

            if kelish and not TIME_RE.match(kelish):
                raise ValueError(
                    f"jadval varag'i {idx}-qatorda noto'g'ri 'kelish' vaqti: {kelish}"
                )
            if jonash and not TIME_RE.match(jonash):
                raise ValueError(
                    f"jadval varag'i {idx}-qatorda noto'g'ri 'jonash' vaqti: {jonash}"
                )

            tartib_raw = str(row.get("tartib", "")).strip()
            if not tartib_raw.isdigit():
                raise ValueError(
                    f"jadval varag'i {idx}-qatorda 'tartib' raqam bo'lishi kerak: {tartib_raw}"
                )

            parsed_jadval.append(
                {
                    "reys_no": reys_no,
                    "yonalish": str(row.get("yonalish", "")).strip(),
                    "tartib": int(tartib_raw),
                    "bekat": bekat,
                    "kelish": kelish,
                    "jonash": jonash,
                    "qatnov_kunlari": str(row.get("qatnov_kunlari", "har kuni"))
                    .strip()
                    .lower(),
                }
            )

        parsed_ozgarishlar: list[dict[str, Any]] = []
        for idx, row in enumerate(ozgarishlar_raw, start=2):
            reys_no = str(row.get("reys_no", "")).strip()
            if not reys_no:
                continue
            parsed_ozgarishlar.append(
                {
                    "row_num": idx,
                    "id": str(row.get("id", "")).strip(),
                    "sana": str(row.get("sana", "")).strip(),
                    "reys_no": reys_no,
                    "tur": str(row.get("tur", "")).strip().lower(),
                    "yangi_vaqt": _normalize_time(row.get("yangi_vaqt")),
                    "izoh": str(row.get("izoh", "")).strip(),
                    "manba": str(row.get("manba", "")).strip().lower(),
                    "holat": str(row.get("holat", "yangi")).strip().lower(),
                }
            )

        self.bekatlar = parsed_bekatlar
        self.jadval = parsed_jadval
        self.ozgarishlar = parsed_ozgarishlar
        self.last_updated = datetime.now(TZ)

    def mark_changes_sent(self, row_nums: list[int]) -> None:
        """ozgarishlar varag'idagi yuborilgan qatorlar holatini 'yuborildi' ga o'zgartiradi."""
    def get_all_user_ids(self) -> list[int]:
        """savollar_log varag'idagi barcha noyob user_id larni qaytaradi."""
        try:
            ws = self.spreadsheet.worksheet("savollar_log")
            rows = ws.get_all_records()
        except Exception:
            return []

        user_ids: set[int] = set()
        for row in rows:
            raw_id = str(row.get("user_id", "")).strip()
            if raw_id.isdigit():
                user_ids.add(int(raw_id))
        return list(user_ids)