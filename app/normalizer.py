import re
from typing import Any
from rapidfuzz import fuzz, process

CYRILLIC_TO_LATIN: dict[str, str] = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo",
    "ж": "j", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m",
    "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
    "ф": "f", "х": "x", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sh",
    "ъ": "'", "ы": "i", "ь": "", "э": "e", "ю": "yu", "я": "ya",
    "ў": "o'", "қ": "q", "ғ": "g'", "ҳ": "h",
}

SUFFIXES = ("gacha", "dan", "ga", "ka", "qa", "da", "ta", "ni")

STOP_WORDS = {
    "poyezd", "elektrichka", "poezd", "reys", "soat", "nechida", "qachon",
    "bormi", "ketadi", "keladi", "yuradi", "bekor", "bugun", "ertaga",
    "ertalab", "kechqurun", "abet", "utrom", "vecherom", "kogda", "v", "na",
}


def detect_script(text: str) -> str:
    cyr_count = sum(1 for ch in text if "а" <= ch.lower() <= "я" or ch.lower() in "ўқғҳё")
    lat_count = sum(1 for ch in text if "a" <= ch.lower() <= "z")
    return "cyrillic" if cyr_count > lat_count else "latin"


def normalize_apostrophes(text: str) -> str:
    for ch in ("‘", "’", "ʻ", "`", "ʼ", "ʹ"):
        text = text.replace(ch, "'")
    return text


def cyrillic_to_latin(text: str) -> str:
    result: list[str] = []
    for ch in text.lower():
        result.append(CYRILLIC_TO_LATIN.get(ch, ch))
    return "".join(result)


def normalize_text(text: str) -> str:
    text = normalize_apostrophes(text.strip().lower())
    text = cyrillic_to_latin(text)
    text = re.sub(r"[^a-z0-9\s':.]", " ", text)
    text = re.sub(r"([a-z])\1{2,}", r"\1", text)
    return re.sub(r"\s+", " ", text).strip()


def extract_time(text: str) -> str | None:
    norm = normalize_text(text)

    match = re.search(r"\b([01]?\d|2[0-3])[:.]([0-5]\d)\b", norm)
    if match:
        return f"{int(match.group(1)):02d}:{match.group(2)}"

    match = re.search(r"\b(?:soat\s*)?([01]?\d|2[0-3])\s*(?:da|ga|larda)\b", norm)
    if match:
        return f"{int(match.group(1)):02d}:00"

    match = re.search(r"\b([01]\d|2[0-3])([0-5]\d)\b", norm)
    if match:
        return f"{match.group(1)}:{match.group(2)}"

    if any(w in norm for w in ("ertalab", "utrom", "sahar")):
        return "06:00"
    if any(w in norm for w in ("abet", "tushlik", "kunduzi", "dnem")):
        return "12:00"
    if any(w in norm for w in ("kechqurun", "kechkurun", "vecherom", "kechasi")):
        return "18:00"

    return None


def strip_suffix(word: str) -> tuple[str, str]:
    for suf in SUFFIXES:
        if len(word) > len(suf) + 2 and word.endswith(suf):
            stem = word[: -len(suf)]
            role = (
                "from"
                if suf == "dan"
                else ("to" if suf in ("ga", "ka", "qa", "gacha") else "unknown")
            )
            return stem, role
    return word, "unknown"


class StationNormalizer:
    def __init__(self, bekatlar: list[dict[str, Any]]) -> None:
        self.alias_map: dict[str, str] = {}
        for item in bekatlar:
            main_name = item["asosiy_nom"].strip()
            candidates = [main_name, item.get("rus_nomi", ""), *item.get("aliaslar", [])]
            for cand in candidates:
                norm_cand = normalize_text(cand)
                if norm_cand:
                    self.alias_map[norm_cand] = main_name

        if "Toshkent janubiy" in self.alias_map.values():
            self.alias_map.setdefault("toshkent", "Toshkent janubiy")
            self.alias_map.setdefault("tashkent", "Toshkent janubiy")

        self.choices = list(self.alias_map.keys())

    def match_station(self, phrase: str, threshold: int = 84) -> str | None:
        norm = normalize_text(phrase)
        if not norm or len(norm) < 3 or norm in STOP_WORDS:
            return None

        if norm in self.alias_map:
            return self.alias_map[norm]

        if not self.choices:
            return None

        best = process.extractOne(norm, self.choices, scorer=fuzz.ratio)
        if best and best[1] >= threshold:
            return self.alias_map[best[0]]
        return None

    def parse_query(self, text: str) -> dict[str, Any]:
        script = detect_script(text)
        time_val = extract_time(text)
        norm = normalize_text(text)
        words = norm.split()

        from_station: str | None = None
        to_station: str | None = None
        found_stations: list[str] = []

        i = 0
        while i < len(words):
            matched = False
            if i + 1 < len(words):
                pair = f"{words[i]} {words[i + 1]}"
                pair_stem, role = strip_suffix(pair)
                station = self.match_station(pair_stem, threshold=86)
                if station:
                    if role == "from" and not from_station:
                        from_station = station
                    elif role == "to" and not to_station and station != from_station:
                        to_station = station
                    if station not in found_stations:
                        found_stations.append(station)
                    i += 2
                    matched = True

            if not matched:
                stem, role = strip_suffix(words[i])
                station = self.match_station(stem, threshold=83)
                if station:
                    if role == "from" and not from_station:
                        from_station = station
                    elif role == "to" and not to_station and station != from_station:
                        to_station = station
                    if station not in found_stations:
                        found_stations.append(station)
                i += 1

        for st in found_stations:
            if not from_station and st != to_station:
                from_station = st
            elif not to_station and st != from_station:
                to_station = st

        return {
            "script": script,
            "time": time_val,
            "from_station": from_station,
            "to_station": to_station,
            "stations": found_stations,
        }