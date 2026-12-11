import csv
from datetime import date
from pathlib import Path
import pytest

from app.query_engine import QueryEngine, runs_on_date


@pytest.fixture(scope="module")
def sample_jadval() -> list[dict]:
    csv_path = Path("data/samples/jadval.csv")
    rows = []
    with csv_path.open(encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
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
    return rows


@pytest.fixture
def engine_with_changes(sample_jadval: list[dict]) -> QueryEngine:
    # 2026-12-12 (shanba) sanasi uchun sun'iy o'zgarishlar
    ozgarishlar = [
        {
            "id": "1",
            "sana": "2026-12-12",
            "reys_no": "6411",
            "tur": "bekor",
            "yangi_vaqt": None,
            "izoh": "Texnik sabablarga ko'ra bekor qilindi",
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
    return QueryEngine(sample_jadval, ozgarishlar)


def test_runs_on_date() -> None:
    saturday = date(2026, 12, 12)  # 6 = shanba
    monday = date(2026, 12, 14)    # 1 = dushanba

    assert runs_on_date("har kuni", saturday) is True
    assert runs_on_date("ish kunlari", saturday) is False
    assert runs_on_date("ish kunlari", monday) is True
    assert runs_on_date("dam olish kunlari", saturday) is True
    assert runs_on_date("1,3,5", monday) is True
    assert runs_on_date("1,3,5", saturday) is False


def test_where_does_it_go(engine_with_changes: QueryEngine) -> None:
    info = engine_with_changes.where_does_it_go("6453")
    assert info is not None
    assert info["origin"] == "Xovos"
    assert info["destination"] == "Toshkent janubiy"
    assert info["departure_time"] == "04:00"
    assert info["arrival_time"] == "07:17"

    assert engine_with_changes.where_does_it_go("99999") is None


def test_trip_info_and_stops(engine_with_changes: QueryEngine) -> None:
    target = date(2026, 12, 12)
    info = engine_with_changes.trip_info("6411", target_date=target)
    assert info is not None
    assert info["origin"] == "Xovos"
    assert info["destination"] == "Toshkent janubiy"
    assert len(info["stops"]) >= 10
    assert info["status_info"]["status"] == "bekor"


def test_next_trains_xovos_to_toshkent_janubiy(engine_with_changes: QueryEngine) -> None:
    target = date(2026, 12, 12)
    res = engine_with_changes.next_trains(
        from_station="Xovos",
        to_station="Toshkent janubiy",
        target_date=target,
    )
    trains = res["trains"]
    assert len(trains) >= 2
    # 6453 (04:00) va 6411 (12:55, bekor qilingan ogohlantirish bilan)
    reys_nos = [t["reys_no"] for t in trains]
    assert "6453" in reys_nos
    assert "6411" in reys_nos

    cancelled = next(t for t in trains if t["reys_no"] == "6411")
    assert cancelled["status_info"]["status"] == "bekor"


def test_next_trains_after_time_filter(engine_with_changes: QueryEngine) -> None:
    target = date(2026, 12, 12)
    res = engine_with_changes.next_trains(
        from_station="Xovos",
        to_station="Toshkent janubiy",
        target_date=target,
        after_time="08:00",
    )
    # 04:00 dagi 6453 filtrlashda chiqib ketishi kerak
    reys_nos = [t["reys_no"] for t in res["trains"]]
    assert "6453" not in reys_nos
    assert "6411" in reys_nos


def test_next_trains_xovos_without_destination_prioritizes_toshkent(
    engine_with_changes: QueryEngine,
) -> None:
    target = date(2026, 12, 12)
    res = engine_with_changes.next_trains(
        from_station="Xovos",
        to_station=None,
        target_date=target,
    )
    trains = res["trains"]
    assert len(trains) >= 3
    # Eng birinchi reyslar asosiy yo'nalish — Toshkent janubiy bo'lishi kerak
    assert trains[0]["final_destination"] == "Toshkent janubiy"