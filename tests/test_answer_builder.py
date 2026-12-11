import csv
from datetime import date, datetime
from pathlib import Path
import pytest

from app.answer_builder import AnswerBuilder, to_cyrillic
from app.config import TZ
from app.query_engine import QueryEngine


@pytest.fixture(scope="module")
def sample_engine() -> QueryEngine:
    csv_path = Path("data/samples/jadval.csv")
    rows = []
    with csv_path.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            rows.append(
                {
                    "reys_no": row["reys_no"].strip(),
                    "yonalish": row["yonalish"].strip(),
                    "tartib": int(row["tartib"]),
                    "bekat": row["bekat"].strip(),
                    "kelish": row["kelish"].strip() or None,
                    "jonash": row["jonash"].strip() or None,
                    "qatnov_kunlari": row["qatnov_kunlari"].strip().lower(),
                }
            )

    ozgarishlar = [
        {
            "id": "1",
            "sana": "2026-12-12",
            "reys_no": "6411",
            "tur": "bekor",
            "yangi_vaqt": None,
            "izoh": "Texnik sabab",
            "manba": "qolda",
            "holat": "yuborildi",
        },
        {
            "id": "2",
            "sana": "2026-12-12",
            "reys_no": "7049",
            "tur": "kechikish",
            "yangi_vaqt": "06:55",
            "izoh": "17 daqiqa kechikadi",
            "manba": "qolda",
            "holat": "yangi",
        },
    ]
    return QueryEngine(rows, ozgarishlar)


def test_answer_builder_20_scenarios(sample_engine: QueryEngine) -> None:
    builder = AnswerBuilder()
    now = datetime(2026, 12, 12, 6, 30, tzinfo=TZ)
    updated = datetime(2026, 12, 12, 6, 0, tzinfo=TZ)
    today = date(2026, 12, 12)

    # 1-2. Xovos -> Toshkent janubiy (lotin va kirill)
    res1 = sample_engine.next_trains("Xovos", "Toshkent janubiy", target_date=today, toshkent_unspecified=True)
    ans1_lat = builder.build_next_trains_answer(res1, script="latin", last_updated=updated, current_dt=now)
    ans1_cyr = builder.build_next_trains_answer(res1, script="cyrillic", last_updated=updated, current_dt=now)
    assert "6453-reys" in ans1_lat
    assert "BEKOR QILINGAN" in ans1_lat
    assert "Toshkent janubiy vokzali ko'rsatildi" in ans1_lat
    assert "bugun 06:00 holatiga" in ans1_lat
    assert "Тошкент жанубий" in ans1_cyr

    # 3-4. Xovosdan manzilsiz qidiruv (lotin va kirill)
    res2 = sample_engine.next_trains("Xovos", None, target_date=today)
    ans2_lat = builder.build_next_trains_answer(res2, script="latin", last_updated=updated, current_dt=now)
    ans2_cyr = builder.build_next_trains_answer(res2, script="cyrillic", last_updated=updated, current_dt=now)
    assert "Xovos bekatidan reyslar" in ans2_lat
    assert "Ховос бекатидан рейслар" in ans2_cyr

    # 5-6. Vaqt filtri bilan topilmagan holat (23:50 dan keyin)
    res3 = sample_engine.next_trains("Xovos", "Toshkent janubiy", target_date=today, after_time="23:50")
    ans3_lat = builder.build_next_trains_answer(res3, script="latin", last_updated=updated, current_dt=now)
    ans3_cyr = builder.build_next_trains_answer(res3, script="cyrillic", last_updated=updated, current_dt=now)
    assert "reys topilmadi" in ans3_lat
    assert "рейс топилмади" in ans3_cyr

    # 7-10. Reys qayergacha boradi (topilgan va topilmagan, lotin va kirill)
    go_ok = sample_engine.where_does_it_go("6453")
    ans_go_lat = builder.build_where_does_it_go_answer(go_ok, "6453", script="latin", last_updated=updated, current_dt=now)
    ans_go_cyr = builder.build_where_does_it_go_answer(go_ok, "6453", script="cyrillic", last_updated=updated, current_dt=now)
    assert "04:00" in ans_go_lat and "07:17" in ans_go_lat
    assert "6453-рейс йўналиши" in ans_go_cyr

    ans_go_none = builder.build_where_does_it_go_answer(None, "9999", script="latin", last_updated=updated, current_dt=now)
    assert "topilmadi" in ans_go_none

    # 11-15. Reys holati (bekor, kechikish, normal, topilmadi)
    st_cancel = sample_engine.trip_info("6411", target_date=today)
    ans_st1 = builder.build_trip_status_answer(st_cancel, "6411", today, script="latin", last_updated=updated, current_dt=now)
    assert "BEKOR QILINGAN" in ans_st1

    st_delay = sample_engine.trip_info("7049", target_date=today)
    ans_st2 = builder.build_trip_status_answer(st_delay, "7049", today, script="latin", last_updated=updated, current_dt=now)
    assert "KECHIKISH" in ans_st2 and "06:55" in ans_st2

    st_ok = sample_engine.trip_info("6453", target_date=today)
    ans_st3 = builder.build_trip_status_answer(st_ok, "6453", today, script="latin", last_updated=updated, current_dt=now)
    assert "bekor qilinmagan" in ans_st3

    ans_st4 = builder.build_trip_status_answer(st_ok, "6453", today, script="cyrillic", last_updated=updated, current_dt=now)
    assert "бекор қилинмаган" in ans_st4

    ans_st_none = builder.build_trip_status_answer(None, "8888", today, script="latin", last_updated=updated, current_dt=now)
    assert "topilmadi" in ans_st_none

    # 16-18. To'liq bekatlar ro'yxati (trip_info)
    ans_info_lat = builder.build_trip_info_answer(st_ok, "6453", today, script="latin", last_updated=updated, current_dt=now)
    ans_info_cyr = builder.build_trip_info_answer(st_ok, "6453", today, script="cyrillic", last_updated=updated, current_dt=now)
    assert "Bekatlar:" in ans_info_lat and "1. Xovos" in ans_info_lat
    assert "Бекатлар:" in ans_info_cyr and "1. Ховос" in ans_info_cyr

    ans_info_none = builder.build_trip_info_answer(None, "8888", today, script="latin", last_updated=updated, current_dt=now)
    assert "topilmadi" in ans_info_none

    # 19-20. Aniqlashtiruvchi javob (lotin va kirill)
    clar_lat = builder.build_clarification_answer(script="latin", last_updated=updated, current_dt=now)
    clar_cyr = builder.build_clarification_answer(script="cyrillic", last_updated=updated, current_dt=now)
    assert "Qaysi bekatdan" in clar_lat
    assert "Қайси бекатдан" in clar_cyr