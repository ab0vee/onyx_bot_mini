import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]


def parse_admin_ids(value: str) -> tuple[int, ...]:
    values = value.split(",")
    try:
        admin_ids = tuple(dict.fromkeys(int(v.strip()) for v in values if v.strip()))
    except ValueError:
        raise ValueError("ADMIN_IDS должен содержать числовые Telegram ID через запятую.") from None
    if any(admin_id <= 0 for admin_id in admin_ids):
        raise ValueError("В ADMIN_IDS укажите ID личных аккаунтов Telegram.")
    return admin_ids


@dataclass(frozen=True)
class Config:
    token: str
    admin_ids: tuple[int, ...]
    db_path: Path
    mini_app_url: str = ""
    mini_app_port: int = 8080

    @classmethod
    def load(cls):
        load_dotenv(ROOT / ".env")
        token = os.getenv("BOT_TOKEN", "").strip()
        if not token:
            raise ValueError("Укажите BOT_TOKEN в .env.")
        admin_ids = parse_admin_ids(os.getenv("ADMIN_IDS", ""))
        url = os.getenv("MINI_APP_URL", "").strip()
        if url:
            parts = urlsplit(url)
            if parts.scheme != "https" or not parts.hostname or parts.path not in ("", "/") or parts.query or parts.fragment:
                raise ValueError("Укажите в MINI_APP_URL корневой HTTPS-адрес приложения.")
        port = int(os.getenv("MINI_APP_PORT", "8080"))
        if not 1 <= port <= 65535:
            raise ValueError("Проверьте MINI_APP_PORT.")
        return cls(token, admin_ids, ROOT / os.getenv("DB_PATH", "data/onyx.sqlite3"), url, port)
