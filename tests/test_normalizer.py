import csv
from pathlib import Path
import pytest
from app.normalizer import StationNormalizer, detect_script, extract_time, normalize_text


@pytest.fixture(scope="module")
def normalizer() -> StationNormalizer:
    csv_path = Path("data/samples/bekatlar.csv")
    bekatlar = []
    with csv_path.open(encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            bekatlar.append(
                {
                    "asosiy_nom": row["asosiy_nom"],
                    "rus_nomi": row["rus_nomi"],
                    "aliaslar": [a.strip() for a in row["aliaslar"].split(",") if a.strip()],
                }
            )
    return StationNormalizer(bekatlar)


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("O'zbekiston", "o'zbekiston"),
        ("O‘zbekiston", "o'zbekiston"),
        ("Oʻzbekiston", "o'zbekiston"),
        ("Yangiyo’l", "yangiyo'l"),
        ("ховосдан", "xovosdan"),
        ("ТОШКЕНТ", "toshkent"),
        ("Ғишткўприк", "g'ishtko'prik"),
        ("Қўқон", "qo'qon"),
        ("Ҳаваст", "havast"),
        ("xovooosdan", "xovosdan"),
    ],
)
def test_normalize_text(raw: str, expected: str) -> None:
    assert normalize_text(raw) == expected


@pytest.mark.parametrize(
    "text,expected_script",
    [
        ("Xovosdan Toshkentga nechida ketadi?", "latin"),
        ("Ховосдан Тошкентга соат 8да", "cyrillic"),
        ("электричка когда отправляется", "cyrillic"),
        ("Guliston poyezdi bormi", "latin"),
    ],
)
def test_detect_script(text: str, expected_script: str) -> None:
    assert detect_script(text) == expected_script


@pytest.mark.parametrize(
    "text,expected_time",
    [
        ("soat 8:30 da bormi", "08:30"),
        ("8.30 dagi poyezd", "08:30"),
        ("0830 reys", "08:30"),
        ("ховосдан тошкентга соат 8да", "08:00"),
        ("soat 19 da", "19:00"),
        ("ertalab nechida yuradi", "06:00"),
        ("утром во сколько", "06:00"),
        ("kechqurun bormi", "18:00"),
        ("vaqti yozilmagan savol", None),
    ],
)
def test_extract_time(text: str, expected_time: str | None) -> None:
    assert extract_time(text) == expected_time


@pytest.mark.parametrize(
    "query,exp_from,exp_to,exp_time",
    [
        ("Xovosdan Toshkent janubiyga nechida ketadi?", "Xovos", "Toshkent janubiy", None),
        ("ховосдан тошкентга соат 8да", "Xovos", "Toshkent janubiy", "08:00"),
        ("Хаваст Ташкент Южный 9:21", "Xovos", "Toshkent janubiy", "09:21"),
        ("Гулистондан Янгиерга соат 11:46 да", "Guliston", "Yangiyer", "11:46"),
        ("yangiyoldan chinozga 15:47", "Yangiyo'l", "Chinoz", "15:47"),
        ("Sirdaryodan Baxtga poyezd bormi", "Sirdaryo", "Baxt", None),
        ("бекободдан тошкент марказийга 6:00", "Bekobod", "Toshkent markaziy", "06:00"),
        ("Oqoltindan Gulistongacha", "Oqoltin", "Guliston", None),
        ("Choshtepadan Raximovaga", "Choshtepa", "Raximova", None),
        ("O'zbekistondan Mustaqillikka", "O'zbekiston", "Mustaqillik", None),
        ("Navro'zdan Paxtaga", "Navro'z", "Paxta", None),
        ("Olmazordan Yangi Chinozga", "Olmazor", "Yangi Chinoz", None),
        ("Boyovutdan Xovosga", "Boyovut", "Xovos", None),
        ("Farxoddan Bekobodga", "Farxod", "Bekobod", None),
        ("O'rta ovuldan Choshtepaga", "O'rta ovul", "Choshtepa", None),
        ("Yangiyer janubiydan Xovosga", "Yangiyer janubiy", "Xovos", None),
        ("janubiydan gulistonga 13.01", "Toshkent janubiy", "Guliston", "13:01"),
        ("severniydan bekobodga 18:34", "Toshkent markaziy", "Bekobod", "18:34"),
        ("xavosdan gulistonga ertalab", "Xovos", "Guliston", "06:00"),
        ("сирдарёдан тошкентга кечкурун", "Sirdaryo", "Toshkent janubiy", "18:00"),
        ("Xovosdan elektrichka nechida ketadi", "Xovos", None, None),
    ],
)
def test_station_parsing(
    normalizer: StationNormalizer,
    query: str,
    exp_from: str | None,
    exp_to: str | None,
    exp_time: str | None,
) -> None:
    res = normalizer.parse_query(query)
    assert res["from_station"] == exp_from
    assert res["to_station"] == exp_to
    assert res["time"] == exp_time