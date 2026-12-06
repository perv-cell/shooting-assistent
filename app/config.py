from __future__ import annotations

import sys
import uuid
from pathlib import Path

APP_NAME = "Помощник огневой кафедры"
APP_ORG = "ОгневаяКафедра"

# Данные пользователя (кроссплатформенно)
DATA_DIR = Path.home() / ".shooting_assistant"
DB_PATH = DATA_DIR / "local.db"
MEDIA_DIR = DATA_DIR / "media"
PROFILES_DIR = DATA_DIR / "import_profiles"
DEVICE_ID_PATH = DATA_DIR / "device_id"
DEFAULT_SERVER_URL = "http://127.0.0.1:8000"


def app_root() -> Path:
    """Корень приложения: исходники или папка рядом с exe (PyInstaller)."""
    if getattr(sys, "frozen", False):
        # onedir: exe рядом с _internal; onefile: распаковка в _MEIPASS
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass)
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def vendor_dir() -> Path:
    return app_root() / "vendor"


def ensure_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    (MEDIA_DIR / "photos").mkdir(exist_ok=True)
    (MEDIA_DIR / "audio").mkdir(exist_ok=True)
    (MEDIA_DIR / "targets").mkdir(exist_ok=True)
    PROFILES_DIR.mkdir(parents=True, exist_ok=True)


def get_or_create_device_id() -> str:
    ensure_dirs()
    if DEVICE_ID_PATH.exists():
        value = DEVICE_ID_PATH.read_text(encoding="utf-8").strip()
        if value:
            return value
    value = str(uuid.uuid4())
    DEVICE_ID_PATH.write_text(value, encoding="utf-8")
    return value
