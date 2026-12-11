from datetime import date, datetime
from typing import Any

from app.config import TZ

TOSHKENT_STATIONS = {"Toshkent janubiy", "Toshkent markaziy"}


def parse_time_minutes(t_str: str | None) -> int | None:
    """HH:MM ko'rinishidagi vaqtni kun boshidan o'tgan daqiqalarga aylantiradi."""
    if not t_str or ":" not in t_str:
        return None
    parts = t_str.strip().split(":")
    if len(parts) != 2 or not (parts[0].isdigit() and parts[1].isdigit()):
        return None
    return int(parts[0]) * 60 + int(parts[1])


def runs_on_date(qatnov_kunlari: str, target_date: date) -> bool:
    """Reys berilgan sanada qatnash-qatnashmasligini tekshiradi."""
    rule = (qatnov_kunlari or "har kuni").strip().lower()
    weekday = target_date.isoweekday()  # 1 = dushanba, 7 = yakshanba

    if rule in {"har kuni", "har_kuni", "daily", ""}:
        return True
    if rule in {"ish kunlari", "ish_kunlari", "weekdays"}:
        return weekday in {1, 2, 3, 4, 5}
    if rule in {"dam olish kunlari", "dam_olish_kunlari", "weekends"}:
        return weekday in {6, 7}

    digits = {int(ch) for ch in rule if ch.isdigit() and 1 <= int(ch) <= 7}
    if digits:
        return weekday in digits
    return True


def _station_matches(stop_station: str, requested_station: str, include_all_toshkent: bool) -> bool:
    """Bekat mosligini tekshiradi (umumiy Toshkent so'ralsa ikkala vokzal ham kiradi)."""
    if include_all_toshkent and requested_station in TOSHKENT_STATIONS:
        return stop_station in TOSHKENT_STATIONS
    return stop_station == requested_station


class QueryEngine:
    """Xotira keshidagi jadval va o'zgarishlar asosida aniq javob qidiruvchi mantiq."""

    def __init__(
        self,
        jadval_rows: list[dict[str, Any]],
        ozgarishlar_rows: list[dict[str, Any]] | None = None,
    ) -> None:
        self.ozgarishlar = ozgarishlar_rows or []
        self.trips: dict[str, list[dict[str, Any]]] = {}
        for row in jadval_rows:
            r_no = str(row["reys_no"]).strip()
            self.trips.setdefault(r_no, []).append(row)

        for r_no in self.trips:
            self.trips[r_no].sort(key=lambda x: int(x["tartib"]))

    def trip_status(self, trip_no: str, target_date: date | None = None) -> dict[str, Any]:
        """Berilgan sana uchun reysning holatini (normal, bekor, kechikish, yangi_vaqt) qaytaradi."""
        d_str = (target_date or datetime.now(TZ).date()).strftime("%Y-%m-%d")
        t_no = str(trip_no).strip()

        matched = [
            item
            for item in self.ozgarishlar
            if str(item.get("reys_no", "")).strip() == t_no
            and str(item.get("sana", "")).strip() == d_str
            and str(item.get("holat", "")).strip().lower() != "yuborilmaydi"
        ]
        if not matched:
            return {"status": "normal", "yangi_vaqt": None, "izoh": None}

        latest = matched[-1]
        return {
            "status": latest.get("tur", "normal"),
            "yangi_vaqt": latest.get("yangi_vaqt"),
            "izoh": latest.get("izoh"),
        }

    def where_does_it_go(self, trip_no: str) -> dict[str, Any] | None:
        """Reys qayerdan boshlanib qayergacha borishini qaytaradi."""
        stops = self.trips.get(str(trip_no).strip())
        if not stops:
            return None
        first_stop = stops[0]
        last_stop = stops[-1]
        return {
            "reys_no": str(trip_no).strip(),
            "yonalish": first_stop.get("yonalish", ""),
            "origin": first_stop["bekat"],
            "destination": last_stop["bekat"],
            "departure_time": first_stop.get("jonash") or first_stop.get("kelish"),
            "arrival_time": last_stop.get("kelish") or last_stop.get("jonash"),
            "qatnov_kunlari": first_stop.get("qatnov_kunlari", "har kuni"),
        }

    def trip_info(self, trip_no: str, target_date: date | None = None) -> dict[str, Any] | None:
        """Reysning barcha bekatlari, vaqtlari va kunlik holatini qaytaradi."""
        summary = self.where_does_it_go(trip_no)
        if not summary:
            return None
        d = target_date or datetime.now(TZ).date()
        stops = self.trips[str(trip_no).strip()]
        status_info = self.trip_status(trip_no, d)
        return {
            **summary,
            "date": d.strftime("%Y-%m-%d"),
            "runs_today": runs_on_date(summary["qatnov_kunlari"], d),
            "status_info": status_info,
            "stops": [
                {
                    "tartib": s["tartib"],
                    "bekat": s["bekat"],
                    "kelish": s.get("kelish"),
                    "jonash": s.get("jonash"),
                }
                for s in stops
            ],
        }

    def next_trains(
        self,
        from_station: str | None = None,
        to_station: str | None = None,
        target_date: date | None = None,
        after_time: str | None = None,
        toshkent_unspecified: bool = False,
    ) -> dict[str, Any]:
        """Berilgan bekatdan (yoki faqat borish bekatiga) keyingi reyslarni topadi."""
        d = target_date or datetime.now(TZ).date()
        after_mins = parse_time_minutes(after_time)
        results: list[dict[str, Any]] = []

        if not from_station and not to_station:
            return {
                "date": d.strftime("%Y-%m-%d"),
                "from_station": None,
                "to_station": None,
                "after_time": after_time,
                "toshkent_default_note": False,
                "trains": [],
            }

        for r_no, stops in self.trips.items():
            if not stops:
                continue
            if not runs_on_date(stops[0].get("qatnov_kunlari", "har kuni"), d):
                continue

            if from_station:
                from_idx = None
                for idx, s in enumerate(stops):
                    if _station_matches(s["bekat"], from_station, toshkent_unspecified):
                        from_idx = idx
                        break
                if from_idx is None:
                    continue
            else:
                from_idx = 0

            dep_stop = stops[from_idx]
            dep_time_str = dep_stop.get("jonash") or dep_stop.get("kelish")
            dep_mins = parse_time_minutes(dep_time_str)
            if dep_mins is None:
                continue

            status_info = self.trip_status(r_no, d)
            effective_mins = dep_mins
            if status_info["status"] in {"kechikish", "yangi_vaqt"} and status_info["yangi_vaqt"]:
                new_m = parse_time_minutes(status_info["yangi_vaqt"])
                if new_m is not None:
                    effective_mins = new_m

            if after_mins is not None and effective_mins < after_mins:
                continue

            arr_stop = stops[-1]
            if to_station:
                to_idx = None
                start_search = from_idx + 1 if from_station else 1
                for idx in range(start_search, len(stops)):
                    if _station_matches(stops[idx]["bekat"], to_station, toshkent_unspecified):
                        to_idx = idx
                        break
                if to_idx is None:
                    continue
                arr_stop = stops[to_idx]
            else:
                if from_idx == len(stops) - 1:
                    continue

            if dep_stop["bekat"] in TOSHKENT_STATIONS and arr_stop["bekat"] in TOSHKENT_STATIONS:
                continue

            arr_time_str = arr_stop.get("kelish") or arr_stop.get("jonash")
            results.append(
                {
                    "reys_no": r_no,
                    "yonalish": stops[0].get("yonalish", ""),
                    "from_station": dep_stop["bekat"],
                    "to_station": arr_stop["bekat"],
                    "departure_time": dep_time_str,
                    "arrival_time": arr_time_str,
                    "final_destination": stops[-1]["bekat"],
                    "status_info": status_info,
                    "_sort_mins": effective_mins,
                }
            )

        results.sort(key=lambda x: x["_sort_mins"])
        for item in results:
            item.pop("_sort_mins", None)

        return {
            "date": d.strftime("%Y-%m-%d"),
            "from_station": from_station,
            "to_station": to_station,
            "after_time": after_time,
            "toshkent_default_note": False,
            "trains": results,
        }