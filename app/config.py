import os
from zoneinfo import ZoneInfo
from dotenv import load_dotenv

load_dotenv()

TZ = ZoneInfo("Asia/Tashkent")

TELEGRAM_BOT_TOKEN = (
    os.getenv("TELEGRAM_BOT_TOKEN") or os.getenv("BOT_TOKEN") or ""
).strip()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
SPREADSHEET_ID = (
    os.getenv("SPREADSHEET_ID") or os.getenv("GOOGLE_SHEETS_ID") or ""
).strip()
GOOGLE_SERVICE_ACCOUNT_FILE = (
    os.getenv("GOOGLE_SERVICE_ACCOUNT_FILE")
    or os.getenv("SERVICE_ACCOUNT_FILE")
    or "service_account.json"
).strip()
GOOGLE_SERVICE_ACCOUNT_JSON = os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()

_admin_raw = os.getenv("ADMIN_TELEGRAM_ID", "0").strip()
ADMIN_TELEGRAM_ID = int(_admin_raw) if _admin_raw.isdigit() else 0

_group_raw = os.getenv("TARGET_GROUP_ID", "0").strip()
try:
    TARGET_GROUP_ID = int(_group_raw) if _group_raw else 0
except ValueError:
    TARGET_GROUP_ID = 0

WEBHOOK_URL: str = os.getenv("WEBHOOK_URL", "").strip().rstrip("/")
WEBHOOK_SECRET: str = os.getenv("WEBHOOK_SECRET", "elektrichka_secret_2026").strip()
TICK_SECRET: str = os.getenv("TICK_SECRET", "tick_secret_2026").strip()