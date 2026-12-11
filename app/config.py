import os
from zoneinfo import ZoneInfo
from dotenv import load_dotenv

# .env faylidagi o'zgaruvchilarni muhitga yuklaymiz
load_dotenv()

# Vaqt mintaqasi har doim Toshkent vaqti bo'ladi
TZ = ZoneInfo("Asia/Tashkent")

# Google Sheets sozlamalari
GOOGLE_CREDENTIALS_FILE = os.getenv("GOOGLE_CREDENTIALS_FILE", "")
GOOGLE_SHEETS_ID = os.getenv("GOOGLE_SHEETS_ID", "")

# Telegram va Gemini kalitlari (keyingi etaplar uchun tayyor turadi)
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")


def validate_sheets_config() -> None:
    """Sheets'ga ulanish uchun zarur sozlamalar borligini tekshiradi."""
    if not GOOGLE_CREDENTIALS_FILE:
        raise ValueError(".env faylida GOOGLE_CREDENTIALS_FILE ko'rsatilmagan!")
    if not os.path.exists(GOOGLE_CREDENTIALS_FILE):
        raise FileNotFoundError(
            f"Service account JSON fayli topilmadi: {GOOGLE_CREDENTIALS_FILE}"
        )
    if not GOOGLE_SHEETS_ID:
        raise ValueError(".env faylida GOOGLE_SHEETS_ID ko'rsatilmagan!")