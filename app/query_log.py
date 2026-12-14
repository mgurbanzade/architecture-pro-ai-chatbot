"""Лог запросов к боту в JSONL (Задание 7): одна строка — один запрос."""
import hashlib
import json
import threading
from pathlib import Path

from . import config

_lock = threading.Lock()


def anonymize(user_id) -> str | None:
    """Telegram id не храним: в лог пишем только короткий хеш (GDPR)."""
    if user_id is None:
        return None
    return hashlib.sha256(str(user_id).encode()).hexdigest()[:12]


def write(record: dict, path: Path | None = None) -> None:
    path = path or config.LOG_DIR / "logs.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(record, ensure_ascii=False)
    with _lock, path.open("a", encoding="utf-8") as f:
        f.write(line + "\n")
