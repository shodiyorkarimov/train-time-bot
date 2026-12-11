import csv
import time
from datetime import datetime
from pathlib import Path
import pytest

from app.ai_parser import AIQueryParser, is_relevant_message
from app.config import TZ
from app.normalizer import StationNormalizer


@pytest.fixture(scope="module")
def stations_and_normalizer() -> tuple[list[str], StationNormalizer]:
    csv_path = Path("data/samples/bekatlar.csv")
    bekatlar = []
    names = []
    with csv_path.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            names.append(row["asosiy_nom"].strip())
            bekatlar.append(
                {
                    "asosiy_nom": row["asosiy_nom"],
                    "rus_nomi": row["rus_nomi"],
                    "aliaslar": [a.strip() for a in row["aliaslar"].split(",") if a.strip()],
                }
            )
    return names, StationNormalizer(bekatlar)


# 40 ta savol to'plami (matn, is_relevant, intent, from_station, to_station, trip_no)
TEST_CASES_40 = [
    ("Xovosdan Toshkent janubiyga nechida ketadi?", True, "next_trains", "Xovos", "Toshkent janubiy", None),
    ("ховосдан тошкентга соат 8да", True, "next_trains", "Xovos", "Toshkent janubiy", None),
    ("6411 bekor bo'ldimi bugun?", True, "trip_status", None, None, "6411"),
    ("7049 qayergacha boradi?", True, "where_does_it_go", None, None, "7049"),
    ("Xovosdan elektrichka nechida ketadi?", True, "next_trains", "Xovos", None, None),
    ("Гулистондан Янгиерга соат 11:46 да борми", True, "next_trains", "Guliston", "Yangiyer", None),
    ("yangiyoldan chinozga 15:47", True, "next_trains", "Yangiyo'l", "Chinoz", None),
    ("Sirdaryodan Baxtga poyezd bormi", True, "next_trains", "Sirdaryo", "Baxt", None),
    ("бекободдан тошкент марказийга 6:00", True, "next_trains", "Bekobod", "Toshkent markaziy", None),
    ("Oqoltindan Gulistongacha", True, "next_trains", "Oqoltin", "Guliston", None),
    ("Choshtepadan Raximovaga", True, "next_trains", "Choshtepa", "Raximova", None),
    ("O'zbekistondan Mustaqillikka", True, "next_trains", "O'zbekiston", "Mustaqillik", None),
    ("Navro'zdan Paxtaga", True, "next_trains", "Navro'z", "Paxta", None),
    ("Olmazordan Yangi Chinozga", True, "next_trains", "Olmazor", "Yangi Chinoz", None),
    ("Boyovutdan Xovosga", True, "next_trains", "Boyovut", "Xovos", None),
    ("Farxoddan Bekobodga", True, "next_trains", "Farxod", "Bekobod", None),
    ("O'rta ovuldan Choshtepaga", True, "next_trains", "O'rta ovul", "Choshtepa", None),
    ("Yangiyer janubiydan Xovosga", True, "next_trains", "Yangiyer janubiy", "Xovos", None),
    ("janubiydan gulistonga 13.01", True, "next_trains", "Toshkent janubiy", "Guliston", None),
    ("severniydan bekobodga 18:34", True, "next_trains", "Toshkent markaziy", "Bekobod", None),
    ("xavosdan gulistonga ertalab", True, "next_trains", "Xovos", "Guliston", None),
    ("сирдарёдан тошкентга кечкурун", True, "next_trains", "Sirdaryo", "Toshkent janubiy", None),
    ("6453 reys hamma bekatlari va vaqti", True, "trip_info", None, None, "6453"),
    ("6412 reys kechikyaptimi?", True, "trip_status", None, None, "6412"),
    ("6418 qayergacha yuradi", True, "where_does_it_go", None, None, "6418"),
    ("Хаваст Ташкент Южный 9:21", True, "next_trains", "Xovos", "Toshkent janubiy", None),
    ("электричка из гулистана в ташкент", True, "next_trains", "Guliston", "Toshkent janubiy", None),
    ("6413 отмена есть сегодня?", True, "trip_status", None, None, "6413"),
    ("7050 маршрут покажите", True, "trip_info", None, None, "7050"),
    ("ertaga xovosdan toshkentga ertalabki poyezd", True, "next_trains", "Xovos", "Toshkent janubiy", None),
    ("bugun kechki elektrichka gulistondan xovosga", True, "next_trains", "Guliston", "Xovos", None),
    ("6414 reys soat nechida jo'naydi", True, "trip_info", None, None, "6414"),
    ("Salom hammaga yaxshimisizlar", False, "other", None, None, None),
    ("Bugun havo juda sovuq ekan", False, "other", None, None, None),
    ("Rahmat kattakon aka", False, "other", None, None, None),
    ("Kimda telefoni zaryadkasi bor", False, "other", None, None, None),
    ("Assalomu alaykum", False, "other", None, None, None),
    ("Tushunarli rahmat", False, "other", None, None, None),
    ("Yaxshi yetib olinglar", False, "other", None, None, None),
    ("Kechirasiz adashib yozibman", False, "other", None, None, None),
]


def test_prefilter_all_40(stations_and_normalizer: tuple[list[str], StationNormalizer]) -> None:
    _, normalizer = stations_and_normalizer
    for query, expected_relevant, *_ in TEST_CASES_40:
        assert is_relevant_message(query, normalizer) is expected_relevant, f"Prefilter xatosi: {query}"


def test_ai_live_sample_accuracy(stations_and_normalizer: tuple[list[str], StationNormalizer]) -> None:
    """Real Gemini API bilan 10 ta asosiy savolda aniqlikni (kamida 90%) tekshiradi."""
    names, _ = stations_and_normalizer
    parser = AIQueryParser(names)
    fixed_now = datetime(2026, 12, 12, 7, 30, tzinfo=TZ)

    sample_10 = [
        ("ховосдан тошкентга соат 8да", "next_trains", "Xovos", "Toshkent janubiy", None),
        ("6411 bekor bo'ldimi bugun?", "trip_status", None, None, "6411"),
        ("7049 qayergacha boradi?", "where_does_it_go", None, None, "7049"),
        ("Xovosdan elektrichka nechida ketadi?", "next_trains", "Xovos", None, None),
        ("бекободдан тошкент марказийга 6:00", "next_trains", "Bekobod", "Toshkent markaziy", None),
        ("6453 reys hamma bekatlari", "trip_info", None, None, "6453"),
        ("Хаваст Ташкент Южный 9:21", "next_trains", "Xovos", "Toshkent janubiy", None),
        ("электричка из гулистана в ташкент", "next_trains", "Guliston", "Toshkent janubiy", None),
        ("6413 отмена есть сегодня?", "trip_status", None, None, "6413"),
        ("ertaga xovosdan toshkentga ertalabki poyezd", "next_trains", "Xovos", "Toshkent janubiy", None),
    ]

    passed = 0
    for query, exp_intent, exp_from, exp_to, exp_trip in sample_10:
        res = parser.parse(query, current_dt=fixed_now)
        ok = (
            res.get("is_train_question") is True
            and res.get("intent") == exp_intent
            and res.get("from_station") == exp_from
            and res.get("to_station") == exp_to
            and res.get("trip_no") == exp_trip
        )
        if ok:
            passed += 1
        else:
            print(f"Farq: '{query}' -> {res}")
        time.sleep(0.3)

    accuracy = (passed / len(sample_10)) * 100
    assert accuracy >= 90.0, f"Aniqlik yetarli emas: {accuracy}%"