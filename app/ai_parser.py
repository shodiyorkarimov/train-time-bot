import json
from datetime import date, datetime
from typing import Any

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from app.config import GEMINI_API_KEY, TZ
from app.normalizer import StationNormalizer, detect_script, normalize_text

# Poyezdga aloqador kalit so'zlar (prefilter uchun)
TRAIN_KEYWORDS = {
    "poyezd", "poezd", "elektrichka", "elektricka", "reys", "reyis",
    "vokzal", "bekat", "stansiya", "soat", "nechida", "qachon", "kogda",
    "bormi", "ketadi", "keladi", "yuradi", "toxtaydi", "to'xtaydi", "toxtab",
    "kelishi", "ketishi", "vaqti", "vaqtlari", "bekor", "otmena", "kechik",
    "opozd", "jadval", "raspisanie", "janubiy", "shimoliy", "markaziy",
    "severniy", "yujniy", "ertalab", "kechqurun", "abet",
}


class ParsedTrainQuery(BaseModel):
    """Gemini qaytarishi shart bo'lgan qat'iy JSON tuzilmasi."""

    is_train_question: bool = Field(
        description="Xabar elektrichka/poyezd jadvali, vaqti yoki reysi haqidami?"
    )
    intent: str = Field(
        description="Savol turi: 'next_trains' | 'where_does_it_go' | 'trip_info' | 'trip_status' | 'other'"
    )
    from_station: str | None = Field(
        default=None,
        description="Jo'nash bekati (asosiy lotin nomida, masalan: 'Xovos', 'Toshkent janubiy', 'Guliston'). Agar faqat borish bekati so'ralgan bo'lsa null qoldiriladi.",
    )
    to_station: str | None = Field(
        default=None,
        description="Borish bekati (asosiy lotin nomida). Umumiy 'Toshkent' deyilsa 'Toshkent janubiy' qo'yiladi.",
    )
    toshkent_unspecified: bool = Field(
        default=False,
        description="Foydalanuvchi 'janubiy' yoki 'markaziy/shimoliy' deb aniqlashtirmasdan shunchaki 'Toshkent' deb yozgan bo'lsa True.",
    )
    trip_no: str | None = Field(
        default=None,
        description="Reys raqami (agar yozilgan bo'lsa, masalan: '6411', '7049')",
    )
    target_date: str | None = Field(
        default=None,
        description="Sana YYYY-MM-DD formatida (bugun, ertaga kabi so'zlardan hisoblanadi).",
    )
    after_time: str | None = Field(
        default=None,
        description="Qaysi vaqtdan keyingi reys kerakligi HH:MM formatida (masalan '08:00').",
    )
    script: str = Field(
        description="Foydalanuvchi xabarining alifbosi: 'latin' yoki 'cyrillic'"
    )


def is_relevant_message(text: str, normalizer: StationNormalizer) -> bool:
    """Xabarda poyezd kalit so'zi, reys raqami yoki bekat nomi borligini tekshiradi."""
    if not text or len(text.strip()) < 3:
        return False

    norm = normalize_text(text)
    words = norm.split()

    # 1. Kalit so'zlardan birortasi bormi?
    if any(kw in norm for kw in TRAIN_KEYWORDS):
        return True

    # 2. 4 xonali reys raqami (masalan 6411, 7049) bormi?
    if any(w.isdigit() and len(w) == 4 for w in words):
        return True

    # 3. Bekat nomlaridan birortasi tanildimi?
    parsed = normalizer.parse_query(text)
    if parsed["stations"]:
        return True

    return False


class AIQueryParser:
    """Gemini Flash yordamida guruh savollarini tahlil qiluvchi klass."""

    def __init__(self, station_names: list[str]) -> None:
        if not GEMINI_API_KEY:
            raise ValueError(".env faylida GEMINI_API_KEY ko'rsatilmagan!")
        self.client = genai.Client(api_key=GEMINI_API_KEY)
        self.model_name = "gemini-3.5-flash-lite"
        self.station_names = station_names

    def parse(self, text: str, current_dt: datetime | None = None) -> dict[str, Any]:
        now = current_dt or datetime.now(TZ)
        today_str = now.strftime("%Y-%m-%d")
        script = detect_script(text)

        system_prompt = f"""
Sen @elektrichkadagilar Telegram guruhidagi yo'lovchilar savolini tahlil qiluvchi yordamchisan.
Bugungi sana: {today_str}, hozirgi vaqt: {now.strftime("%H:%M")} (Asia/Tashkent).

Mavjud rasmiy bekat nomlari ro'yxati (faqat shu nomlardan foydalan):
{", ".join(self.station_names)}

Qoidalar:
1. Foydalanuvchi xato, qisqa, kirill yoki lotin aralash yozishi mumkin ("ховосдан", "xavos", "Gukistonga" -> "Guliston", "ташкент", "severniy", "yujniy"). Imlo xatolarini to'g'rilab, ro'yxatdagi eng yaqin rasmiy bekat nomini tanla.
2. Agar foydalanuvchi "Toshkent" yoki "Ташкент" deb yozib, janubiy yoki shimoliy/markaziy ekanini aytmasa:
  - bekat sifatida "Toshkent janubiy" ni tanla
  - "toshkent_unspecified": true qilib belgilagin.
3. "Severniy" / "Шимолий" -> "Toshkent markaziy". "Yujniy" / "Южный" -> "Toshkent janubiy".
4. "ertaga" -> {(now.date()).isoformat()} dan 1 kun keyingi sana; "bugun" -> {today_str}.
5. Agar reys qayergacha borishi so'ralsa ("6453 qayergacha boradi") -> intent = "where_does_it_go".
6. Agar reys bekor qilinganmi yoki kechikayaptimi deb so'ralsa ("6411 bekor bo'ldimi") -> intent = "trip_status".
7. Agar aniq reysning barcha bekatlari va vaqti so'ralsa -> intent = "trip_info".
8. Agar bir bekatdan ikkinchi bekatga, faqat bir bekatdan ("Xovosdan nechida") YOKI faqat bir bekatga ("gulistonga elektrichka bormi", "Gulistonga nechida to'xtaydi") qachon poyezd borligi so'ralsa -> intent = "next_trains".
   - Agar jo'nash bekati aytilmagan bo'lsa ("gulistonga elektrichka bormi"): from_station = null, to_station = "Guliston".
9. Agar xabar poyezd/elektrichkaga umuman aloqador bo'lmasa -> is_train_question = false, intent = "other".
10. "script" maydoni: xabar asosan kirill harflarda bo'lsa "cyrillic", aks holda "latin".

Misollar:
- "ховосдан тошкентга соат 8да" -> {{"is_train_question": true, "intent": "next_trains", "from_station": "Xovos", "to_station": "Toshkent janubiy", "toshkent_unspecified": true, "trip_no": null, "target_date": "{today_str}", "after_time": "08:00", "script": "cyrillic"}}
- "gulistonga elektrichka bormi" -> {{"is_train_question": true, "intent": "next_trains", "from_station": null, "to_station": "Guliston", "toshkent_unspecified": false, "trip_no": null, "target_date": "{today_str}", "after_time": null, "script": "latin"}}
- "Gukistonga nechida to'xtaydi" -> {{"is_train_question": true, "intent": "next_trains", "from_station": null, "to_station": "Guliston", "toshkent_unspecified": false, "trip_no": null, "target_date": "{today_str}", "after_time": null, "script": "latin"}}
- "6411 bekor bo'ldimi bugun?" -> {{"is_train_question": true, "intent": "trip_status", "from_station": null, "to_station": null, "toshkent_unspecified": false, "trip_no": "6411", "target_date": "{today_str}", "after_time": null, "script": "latin"}}
- "7049 qayergacha boradi" -> {{"is_train_question": true, "intent": "where_does_it_go", "from_station": null, "to_station": null, "toshkent_unspecified": false, "trip_no": "7049", "target_date": "{today_str}", "after_time": null, "script": "latin"}}
- "Xovosdan elektrichka nechida ketadi" -> {{"is_train_question": true, "intent": "next_trains", "from_station": "Xovos", "to_station": null, "toshkent_unspecified": false, "trip_no": null, "target_date": "{today_str}", "after_time": null, "script": "latin"}}
"""

        response = self.client.models.generate_content(
            model=self.model_name,
            contents=text,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                response_mime_type="application/json",
                response_schema=ParsedTrainQuery,
                temperature=0.0,
            ),
        )

        data = json.loads(response.text)
        data["script"] = script
        if not data.get("target_date"):
            data["target_date"] = today_str
        return data