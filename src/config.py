import os
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

load_dotenv()


USER_HANDLE = os.getenv("CLIENT_USERNAME")
USER_PASSWORD = os.getenv("CLIENT_PASSWORD")
UPLOAD_PATH = "uploads"
ROOT_DIR = os.getenv("ROOT_DIR")
WEB_PATH = os.path.join(ROOT_DIR, "src/static")
UPLOAD_FOLDER = os.path.join(WEB_PATH, UPLOAD_PATH)
# Kept outside src/static, which the web app serves to anyone who can reach it.
QUEUE_DB_PATH = os.path.join(ROOT_DIR, "data", "queue.db")
TIMEZONE = ZoneInfo(os.getenv("TZ") or "America/Toronto")
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg"}
