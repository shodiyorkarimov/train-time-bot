import html
from datetime import date, datetime
from typing import Any

from app.config import TZ

LATIN_DIGRAPHS = [
    ("o'", "ў"), ("o‘", "ў"), ("oʻ", "ў"), ("o`", "ў"),
    ("g'", "ғ"), ("g‘", "ғ"), ("gʻ", "ғ"), ("g`", "ғ"),
    ("sh", "ш"), ("ch", "ч"), ("yo", "ё"), ("yu", "ю"), ("ya", "я"), ("ts", "ц"),
    ("O'", "Ў"), ("O‘", "Ў"), ("Oʻ", "Ў"), ("O`", "Ў"),
    ("G'", "Ғ"), ("G‘", "Ғ"), ("Gʻ", "Ғ"), ("G`", "Ғ"),
    ("Sh", "Ш"), ("Ch", "Ч"), ("Yo", "Ё"), ("Yu", "Ю"), ("Ya", "Я"), ("Ts", "Ц"),
    ("SH", "Ш"), ("CH", "Ч"), ("YO", "Ё"), ("YU", "Ю"), ("YA", "Я"), ("TS", "Ц"),
]

LATIN_CHARS = {
    "a": "а", "b": "б", "d": "д", "e": "е", "f": "ф", "g": "г", "h": "ҳ",
    "i": "и", "j": "ж", "k": "к", "l": "л", "m": "м", "n": "н", "o": "о",
    "p": "п", "q": "қ", "r": "р", "s": "с", "t": "т", "u": "у", "v": "в",
    "x": "х", "y": "й", "z": "з",
    "A": "А", "B": "Б", "D": "Д", "E": "Е", "F": "Ф", "G": "Г", "H": "Ҳ",
    "I": "И", "J": "Ж", "K": "К", "L": "Л", "M": "М", "N": "Н", "O": "О",
    "P": "П", "Q": "Қ", "R": "Р", "S": "С", "T": "Т", "U": "У", "V": "В",
    "X": "Х", "Y": "Й", "Z": "З",
}


def to_cyrillic(text: str) -> str:
    """Lotincha o'zbek matnini HTML teglarga tegmasdan kirill alifbosiga o'giradi."""
    parts = text.split("<")
    converted_parts: list[str] = []
    for idx, part in enumerate(parts):
        if idx == 0:
            converted_parts.append(_convert_plain_to_cyrillic(part))
        else:
            if ">" in part:
                tag, rest = part.split(">", 1)
                converted_parts.append(f"<{tag}>{_convert_plain_to_cyrillic(rest)}")
            else:
                converted_parts.append(_convert_plain_to_cyrillic(part))
    return "".join(converted_parts)


def _convert_plain_to_cyrillic(text: str) -> str:
    res = text
    for lat, cyr in LATIN_DIGRAPHS:
        res = res.replace(lat, cyr)
    return "".join(LATIN_CHARS.get(ch, ch) for ch in res)


def _spaced_header(station_name: str, suffix: str = "DAN") -> str:
    """Xovos -> X O V O S D A N ko'rinishida kengaytirilgan sarlavha yasaydi."""
    clean = station_name.strip()
    if clean.lower().startswith("toshkent"):
        base = "TOSHKENT"
    else:
        base = clean.upper()
    full_word = f"{base}{suffix}"
    tokens: list[str] = []
    i = 0
    while i < len(full_word):
        if i + 1 < len(full_word) and full_word[i : i + 2] in {"SH", "CH", "O'", "G'", "O‘", "G‘"}:
            tokens.append(full_word[i : i + 2])
            i += 2
        elif full_word[i] == " ":
            tokens.append(" ")
            i += 1
        else:
            tokens.append(full_word[i])
            i += 1
    return " ".join(tokens)


def format_status_badge(status_info: dict[str, Any]) -> str:
    st = status_info.get("status", "normal")
    if st == "bekor":
        izoh = html.escape(status_info.get("izoh") or "bekor qilingan")
        return f"⚠️ <b>BEKOR QILINGAN</b> ({izoh})"
    if st == "kechikish":
        yangi = html.escape(status_info.get("yangi_vaqt") or "")
        izoh = html.escape(status_info.get("izoh") or "kechikmoqda")
        vaqt_qism = f" → yangi vaqt: <code>{yangi}</code>" if yangi else ""
        return f"⏳ <b>KECHIKISH</b> ({izoh}{vaqt_qism})"
    if st == "yangi_vaqt":
        yangi = html.escape(status_info.get("yangi_vaqt") or "")
        return f"🕒 <b>VAQTI O'ZGARGAN</b> → <code>{yangi}</code>"
    if st == "tiklandi":
        return "✅ Qatnov tiklangan"
    return ""


def format_updated_footer(last_updated: datetime | None, now: datetime) -> str:
    if not last_updated:
        return f"ℹ️ <i>Jadval: {now.strftime('%H:%M')} holatiga</i>"
    if last_updated.date() == now.date():
        return f"ℹ️ <i>Jadval: bugun {last_updated.strftime('%H:%M')} holatiga</i>"
    return f"ℹ️ <i>Jadval: {last_updated.strftime('%d.%m %H:%M')} holatiga</i>"


def format_date_label(target_date: date, now: datetime) -> str:
    delta = (target_date - now.date()).days
    if delta == 0:
        return "Bugungi"
    if delta == 1:
        return "Ertangi"
    return f"{target_date.strftime('%d.%m.%Y')} kungi"


def _format_route_label(origin: str, destination: str, yonalish: str = "") -> str:
    o_esc = html.escape(origin)
    d_esc = html.escape(destination)
    base = f"{o_esc} - {d_esc}"
    y_low = yonalish.lower()
    if "bekobod" in y_low and "bekobod" not in base.lower():
        return f"{base} (Bekobod)"
    return base


def _is_toshkent_bound(train: dict[str, Any]) -> bool:
    dest = str(train.get("final_destination", "")).lower()
    return "toshkent" in dest


class AnswerBuilder:
    """QueryEngine natijalaridan HTML formatda javob yig'uvchi klass."""

    def build_next_trains_answer(
        self,
        result: dict[str, Any],
        script: str = "latin",
        last_updated: datetime | None = None,
        current_dt: datetime | None = None,
    ) -> str:
        now = current_dt or datetime.now(TZ)
        target_d = date.fromisoformat(result["date"])
        date_adj = format_date_label(target_d, now)

        from_st = result["from_station"]
        to_st = result["to_station"]
        trains = result["trains"]
        after_time = result.get("after_time")

        if from_st:
            header_spaced = _spaced_header(from_st, "DAN")
        else:
            header_spaced = _spaced_header(to_st or "", "GA")

        if not trains:
            vaqt_qism = f" (soat <code>{html.escape(after_time)}</code> dan keyin)" if after_time else ""
            if from_st and to_st:
                msg = (
                    f"🔵 <b>{header_spaced}</b> 🔵\n"
                    f"<i>{date_adj} jadval</i>\n\n"
                    f"<b>{html.escape(from_st)} - {html.escape(to_st)}</b> yo'nalishida{vaqt_qism} elektrichka topilmadi."
                )
            elif from_st:
                msg = (
                    f"🔵 <b>{header_spaced}</b> 🔵\n"
                    f"<i>{date_adj} jadval</i>\n\n"
                    f"<b>{html.escape(from_st)}</b> bekatidan{vaqt_qism} elektrichka topilmadi."
                )
            else:
                msg = (
                    f"🔵 <b>{header_spaced}</b> 🔵\n"
                    f"<i>{date_adj} jadval</i>\n\n"
                    f"<b>{html.escape(to_st or '')}</b> bekatiga{vaqt_qism} elektrichka topilmadi."
                )
            msg += f"\n\n{format_updated_footer(last_updated, now)}"
            return to_cyrillic(msg) if script == "cyrillic" else msg

        lines: list[str] = [
            f"🔵 <b>{header_spaced}</b> 🔵",
            f"<i>{date_adj} jadval</i>",
            "",
        ]

        alerts = [
            f"• <b>{_format_route_label(t.get('from_station', from_st), t.get('to_station', to_st or t['final_destination']), t.get('yonalish', ''))}</b> (<code>{t['departure_time']}</code>): {format_status_badge(t['status_info'])}"
            for t in trains
            if t["status_info"].get("status") in {"bekor", "kechikish", "yangi_vaqt"}
        ]
        if alerts:
            lines.append("⚠️ <b>O'zgarishlar:</b>")
            lines.extend(alerts)
            lines.append("")

        if to_st:
            for t in trains:
                orig_name = t.get("from_station", from_st)
                dest_name = t.get("to_station", to_st)
                route_str = _format_route_label(orig_name, dest_name, t.get("yonalish", ""))
                badge = format_status_badge(t["status_info"])
                badge_str = f"  {badge}" if badge else ""
                lines.append(
                    f"<b>{route_str}</b> — <code>{t['departure_time']} - {t['arrival_time']}</code>{badge_str}"
                )
        else:
            toshkent_trains = sorted(
                [t for t in trains if _is_toshkent_bound(t)],
                key=lambda x: x["departure_time"],
            )
            other_trains = sorted(
                [t for t in trains if not _is_toshkent_bound(t)],
                key=lambda x: x["departure_time"],
            )

            if toshkent_trains:
                for t in toshkent_trains:
                    orig_name = t.get("from_station", from_st)
                    route_str = _format_route_label(orig_name, t["final_destination"], t.get("yonalish", ""))
                    badge = format_status_badge(t["status_info"])
                    badge_str = f"  {badge}" if badge else ""
                    lines.append(
                        f"<b>{route_str}</b> — <code>{t['departure_time']} - {t['arrival_time']}</code>{badge_str}"
                    )

            if toshkent_trains and other_trains:
                lines.append("")

            if other_trains:
                for t in other_trains:
                    orig_name = t.get("from_station", from_st)
                    route_str = _format_route_label(orig_name, t["final_destination"], t.get("yonalish", ""))
                    badge = format_status_badge(t["status_info"])
                    badge_str = f"  {badge}" if badge else ""
                    lines.append(
                        f"<b>{route_str}</b> — <code>{t['departure_time']} - {t['arrival_time']}</code>{badge_str}"
                    )

        lines.append(f"\n{format_updated_footer(last_updated, now)}")
        final_text = "\n".join(lines)
        return to_cyrillic(final_text) if script == "cyrillic" else final_text

    def build_where_does_it_go_answer(
        self,
        info: dict[str, Any] | None,
        trip_no: str,
        script: str = "latin",
        last_updated: datetime | None = None,
        current_dt: datetime | None = None,
    ) -> str:
        now = current_dt or datetime.now(TZ)
        if not info:
            msg = "Bu reys jadvalda topilmadi. Qaysi bekatdan qayergacha ketishingizni yozing."
            msg += f"\n\n{format_updated_footer(last_updated, now)}"
            return to_cyrillic(msg) if script == "cyrillic" else msg

        route_str = _format_route_label(info["origin"], info["destination"], info.get("yonalish", ""))
        msg = (
            f"🚆 <b>{route_str}</b> — <code>{info['departure_time']} - {info['arrival_time']}</code>\n"
            f"• Qatnov kunlari: {html.escape(info['qatnov_kunlari'])}\n\n"
            f"{format_updated_footer(last_updated, now)}"
        )
        return to_cyrillic(msg) if script == "cyrillic" else msg

    def build_trip_status_answer(
        self,
        info: dict[str, Any] | None,
        trip_no: str,
        target_date: date,
        script: str = "latin",
        last_updated: datetime | None = None,
        current_dt: datetime | None = None,
    ) -> str:
        now = current_dt or datetime.now(TZ)
        date_adj = format_date_label(target_date, now)

        if not info:
            msg = "Bu reys jadvalda topilmadi. Qaysi bekatdan va nechida ketishini yozing."
            msg += f"\n\n{format_updated_footer(last_updated, now)}"
            return to_cyrillic(msg) if script == "cyrillic" else msg

        route_str = _format_route_label(info["origin"], info["destination"], info.get("yonalish", ""))
        badge = format_status_badge(info["status_info"])
        if badge:
            status_line = badge
        elif not info["runs_today"]:
            status_line = f"ℹ️ {date_adj} jadvalda bu elektrichka qatnamaydi (qatnov kunlari: {html.escape(info['qatnov_kunlari'])})."
        else:
            status_line = f"✅ {date_adj} jadval bo'yicha o'z vaqtida qatnaydi."

        msg = (
            f"{status_line}\n"
            f"<b>{route_str}</b> — <code>{info['departure_time']} - {info['arrival_time']}</code>\n\n"
            f"{format_updated_footer(last_updated, now)}"
        )
        return to