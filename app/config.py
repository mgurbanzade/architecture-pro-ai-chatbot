"""Настройки бота. Всё задаётся переменными окружения или файлом .env."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _path(name: str, default: Path) -> Path:
    value = os.getenv(name)
    return Path(value) if value else default


KB_DIR = _path("KB_DIR", ROOT / "knowledge_base")
INDEX_DIR = _path("INDEX_DIR", ROOT / "index")
LOG_DIR = _path("LOG_DIR", ROOT / "logs")

# Пустая строка OPENAI_BASE_URL= из .env попадает в окружение, и SDK OpenAI берёт её
# как адрес API («Request URL is missing an 'http://' or 'https://' protocol»).
# Поэтому пустое значение убираем и всегда передаём адрес явно.
if not os.getenv("OPENAI_BASE_URL", "").strip():
    os.environ.pop("OPENAI_BASE_URL", None)
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL") or "https://api.openai.com/v1"
LLM_MODEL = os.getenv("OPENAI_MODEL", "gpt-6-luna")
REASONING_EFFORT = os.getenv("OPENAI_REASONING_EFFORT", "none")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "text-embedding-3-small")

# Чанкинг: размер и перекрытие в словах (задание: 100–300 слов)
CHUNK_SIZE_WORDS = int(os.getenv("CHUNK_SIZE_WORDS", "200"))
CHUNK_OVERLAP_WORDS = int(os.getenv("CHUNK_OVERLAP_WORDS", "40"))

# Поиск: сколько кандидатов достать из индекса, сколько отдать в промпт,
# и минимальная косинусная близость, ниже которой чанк считается нерелевантным
FETCH_K = int(os.getenv("FETCH_K", "20"))
TOP_K = int(os.getenv("TOP_K", "5"))
# Не больше N чанков из одного документа в промпте: иначе вопрос с именем героя
# («От кого Aldric получил меч?») заполняет все 5 мест его биографией, а ответ лежит
# в документе о другом персонаже. Если других релевантных документов нет — добираем из того же.
MAX_CHUNKS_PER_SOURCE = int(os.getenv("MAX_CHUNKS_PER_SOURCE", "2"))
# 0.45 — середина зазора между худшим релевантным (0.51) и лучшим нерелевантным (0.39) вопросом,
# см. scripts/calibrate_min_score.py и logs/min_score_calibration.json
MIN_SCORE = float(os.getenv("MIN_SCORE", "0.45"))

GUARDS = os.getenv("GUARDS", "on")

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
ALLOWED_USER_IDS = {
    int(x) for x in os.getenv("ALLOWED_USER_IDS", "").replace(" ", "").split(",") if x
}

# Цены за 1M токенов для оценки стоимости в логах (USD)
PRICE_IN = float(os.getenv("PRICE_IN_PER_M", "0.10"))
PRICE_OUT = float(os.getenv("PRICE_OUT_PER_M", "0.50"))
