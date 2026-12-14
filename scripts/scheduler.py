"""Задание 6: встроенный планировщик для Docker-сервиса updater.

Каждый день в UPDATE_AT (по умолчанию 06:00, часовой пояс из TZ) запускает
scripts/update_index.py. При старте контейнера, если индекса нет, строит его сразу.

    UPDATE_AT=06:00 TZ=Europe/Helsinki python scripts/scheduler.py
"""
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.vectorstore import index_exists  # noqa: E402

UPDATE_AT = os.getenv("UPDATE_AT", "06:00")
SCRIPT = Path(__file__).resolve().parent / "update_index.py"


def run_update() -> None:
    print(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] запуск обновления индекса", flush=True)
    code = subprocess.call([sys.executable, str(SCRIPT)])
    print(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] обновление завершено, код {code}", flush=True)


def next_run(now: datetime) -> datetime:
    hour, minute = map(int, UPDATE_AT.split(":"))
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    return target if target > now else target + timedelta(days=1)


def main() -> None:
    if not index_exists():
        run_update()
    while True:
        target = next_run(datetime.now())
        print(f"следующее обновление: {target:%Y-%m-%d %H:%M} ({os.getenv('TZ', 'local')})", flush=True)
        time.sleep(max(1, (target - datetime.now()).total_seconds()))
        run_update()


if __name__ == "__main__":
    main()
