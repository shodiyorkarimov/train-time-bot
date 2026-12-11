from datetime import date, datetime
from typing import Any

from app.config import TZ

# Qatnov kunlari raqamlari (Python weekday: 0=Dushanba .. 6=Yakshanba -> 1..7)
DAY_NAMES_UZ = {
    1: "dushanba",
    2: "seshanba",
    3: "chorshanba",
    4: "payshanba",
    5: "juma",
    6: "shanba",
    7: "yakshanba",
}


def runs_on_date(qatnov_kunlari: str, target_date: date) -> bool:
    """Reys berilgan sanada yurish-yurmasligini tekshiradi."""
    val = qatnov_kunlari.strip().lower()
    weekday_num = target_date.isoweekday()  # 1 = dushanba, 7 = yakshanba

    if val == "har kuni":
        return True
    if val == "ish kunlari":
        return weekday_num in {1, 2, 3, 4, 5}
    if val == "dam olish kunlari":
        return weekday_num in {6, 7}

    # Masalan: "1,3,5" yoki "6,7"
    parts = [p.strip() for p in val.split(",") if p.strip().isdigit()]
    return str(weekday_num) in parts


def time_to_minutes(hhmm: str) -> int:
    """HH:MM vaqtni kun boshidan o'tgan daqiqalarga aylantiradi."""
    h, m = map(int, hhmm.split(":"))
    return h * 60 + m


class QueryEngine:
    """Xotira keshidagi jadval va o'zgarishlar asosida aniq qidiruv tizimi."""

    def __init__(
        self,
        jadval: list[dict[str, Any]],
        ozgarishlar: list[dict[str, Any]] | None = None,
    ) -> None:
        self.ozgarishlar = ozgarishlar or []
        # Reyslarni reys_no bo'yicha guruhlab, bekatlarni 'tartib' bo'yicha saralaymiz
        self.trips: dict[str, list[dict[str, Any]]] = {}
        for row in jadval:
            r_no = row["reys_no"]
            self.trips.setdefault(r_no, []).append(row)

        for r_no in self.trips:
            self.trips[r_no].sort(key=lambda x: x["tartib"])

    def trip_status(self, trip_no: str, target_date: date | None = None) -> dict[str, Any]:
        """ozgarishlar varag'idan reysning berilgan sanadagi holatini tekshiradi."""
        d = target_date or datetime.now(TZ).date()
        date_str = d.strftime("%Y-%m-%d")
        alt_date_str = d.strftime("%d.%m.%Y")

        matched_changes = [
            ch
            for ch in self.ozgarishlar
            if ch.get("reys_no") == str(trip_no).strip()
            and ch.get("sana") in {date_str, alt_date_str}
            and ch.get("holat") != "yuborilmaydi"
        ]

        if not matched_changes:
            return {"status": "normal", "changes": []}

        # Oxirgi kiritilgan o'zgarish asosiy hisoblanadi
        latest = matched_changes[-1]
        return {
            "status": latest.get("tur", "normal"),  # bekor, kechikish, yangi_vaqt, tiklandi
            "yangi_vaqt": latest.get("yangi_vaqt"),
            "izoh": latest.get("izoh", ""),
            "changes": matched_changes,
        }

    def trip_info(self, trip_no: str, target_date: date | None = None) -> dict[str, Any] | None:
        """Bitta reysning to'liq yo'nalishi, bekatlari va holatini qaytaradi."""
        stops = self.trips.get(str(trip_no).strip())
        if not stops:
            return None

        d = target_date or datetime.now(TZ).date()
        first = stops[0]
        last = stops[-1]
        status_info = self.trip_status(trip_no, d)

        return {
            "reys_no": str(trip_no).strip(),
            "yonalish": first.get("yonalish", f"{first['bekat']} - {last['bekat']}"),
            "origin": first["bekat"],
            "destination": last["bekat"],
            "departure_time": first.get("jonash") or first.get("kelish"),
            "arrival_time": last.get("kelish") or last.get("jonash"),
            "qatnov_kunlari": first.get("qatnov_kunlari", "har kuni"),
            "runs_today": runs_on_date(first.get("qatnov_kunlari", "har kuni"), d),
            "stops": stops,
            "status_info": status_info,
        }

    def where_does_it_go(self, trip_no: str) -> dict[str, Any] | None:
        """Reys qayerdan boshlanib, qayergacha borishini qaytaradi."""
        info = self.trip_info(trip_no)
        if not info:
            return None
        return {
            "reys_no": info["reys_no"],
            "origin": info["origin"],
            "destination": info["destination"],
            "departure_time": info["departure_time"],
            "arrival_time": info["arrival_time"],
            "qatnov_kunlari": info["qatnov_kunlari"],
        }

    def next_trains(
        self,
        from_station: str,
        to_station: str | None = None,
        target_date: date | None = None,
        after_time: str | None = None,
        toshkent_unspecified: bool = False,
    ) -> dict[str, Any]:
        """Berilgan bekatdan keyingi reyslarni topadi."""
        d = target_date or datetime.now(TZ).date()
        after_mins = time_to_minutes(after_time) if after_time else None

        results: list[dict[str, Any]] = []

        for r_no, stops in self.trips.items():
            if not stops:
                continue

            # Shu sanada yurishini tekshirish
            if not runs_on_date(stops[0].get("qatnov_kunlari", "har kuni"), d):
                continue

            from_idx = next(
                (i for i, s in enumerate(stops) if s["bekat"] == from_station),
                None,
            )
            if from_idx is None:
                continue

            dep_time = stops[from_idx].get("jonash") or stops[from_idx].get("kelish")
            if not dep_time:
                continue

            # Agar to_station ko'rsatilgan bo'lsa, undan keyingi bekatlarda borligini tekshiramiz
            arr_time: str | None = None
            dest_station = stops[-1]["bekat"]

            if to_station:
                to_idx = next(
                    (
                        i
                        for i in range(from_idx + 1, len(stops))
                        if stops[i]["bekat"] == to_station
                    ),
                    None,
                )
                if to_idx is None:
                    continue
                arr_time = stops[to_idx].get("kelish") or stops[to_idx].get("jonash")
                dest_station = to_station
            else:
                # Borish manzili ko'rsatilmagan bo'lsa, oxirgi bekat manzil bo'ladi (oxirgi bekatning o'zi bundan mustasno)
                if from_idx == len(stops) - 1:
                    continue
                arr_time = stops[-1].get("kelish") or stops[-1].get("jonash")

            # Vaqt bo'yicha filtrlash (agar so'ralgan bo'lsa)
            if after_mins is not None and time_to_minutes(dep_time) < after_mins:
                continue

            status_info = self.trip_status(r_no, d)

            results.append(
                {
                    "reys_no": r_no,
                    "from_station": from_station,
                    "to_station": dest_station,
                    "final_destination": stops[-1]["bekat"],
                    "departure_time": dep_time,
                    "arrival_time": arr_time,
                    "qatnov_kunlari": stops[0].get("qatnov_kunlari", "har kuni"),
                    "status_info": status_info,
                }
            )

        # Vaqt bo'yicha tartiblash
        results.sort(key=lambda x: time_to_minutes(x["departure_time"]))

        # Agar Xovosdan chiqib borish manzili aytilmagan bo'lsa, Toshkent janubiy yo'nalishini birinchi chiqaramiz
        if from_station == "Xovos" and not to_station:
            results.sort(
                key=lambda x: (
                    0 if x["final_destination"] == "Toshkent janubiy" else 1,
                    time_to_minutes(x["departure_time"]),
                )
            )

        return {
            "from_station": from_station,
            "to_station": to_station,
            "date": d.strftime("%Y-%m-%d"),
            "after_time": after_time,
            "toshkent_default_note": toshkent_unspecified,
            "trains": results,
        }