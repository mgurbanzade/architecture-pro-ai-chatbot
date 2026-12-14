# RAG-бот базы знаний QuantumForge Software

Проектная работа 7 спринта: бот отвечает на вопросы сотрудников по базе знаний. Он находит фрагменты документов в векторном индексе FAISS, отвечает через LLM со ссылками на источники и честно пишет «Я не знаю», если ответа в базе нет. Интерфейс — Telegram и консоль.

Решения по заданиям и ссылки на файлы — в [Project_template.md](Project_template.md).

## Стек

| Что | Чем |
|---|---|
| LLM | OpenAI `gpt-6-luna`, `reasoning_effort=none`, Chain-of-Thought в ответе |
| Эмбеддинги | OpenAI `text-embedding-3-small` (1536) |
| Векторная БД | FAISS (`IndexFlatIP`, косинусная близость) через LangChain |
| Интерфейс | Telegram (`python-telegram-bot`), консоль (`app/cli.py`) |
| Запуск | Docker Compose: `bot` и `updater` (ежедневное обновление индекса) |

## Структура

```
app/                 бот: конфиг, нарезка, индекс, защита, промпты, RAG, CLI, Telegram
scripts/             подготовка базы, индекс, тесты, обновление, оценка
knowledge_base/      база знаний (Markdown)
terms_map.json       словарь замен: исходное → вымышленное
index/               FAISS-индекс и манифест (создаётся скриптом)
logs/                логи запросов, обновлений, тестов
tests/               серия тестов защиты и golden set
docs/                отчёты по заданиям и диаграммы PlantUML
data/                исходные тексты вики (raw), новый документ (incoming), удалённые сущности (removed)
screenshots/         10 скриншотов Telegram: 5 ответов и 5 «Я не знаю»
```

## Запуск локально

Нужен Python 3.10+ (в Docker — 3.11).

```bash
cp .env.example .env            # вписать OPENAI_API_KEY (и TELEGRAM_BOT_TOKEN для Telegram)
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python scripts/build_index.py                   # индекс с нуля
python scripts/search_index.py "Кто обучал Aldric of Hollin?"   # поиск без LLM
python -m app.cli                               # консольный бот
python -m app.cli -v "Где находится Dun Varrak?"  # один вопрос + найденные чанки
python -m app.telegram_bot                      # Telegram-бот
```

Полный прогон всех шагов, которым нужен OpenAI, с сохранением логов:

```bash
bash scripts/run_poc.sh 1   # индекс, примеры поиска, порог MIN_SCORE, проверка «узнаёт ли LLM мир»
bash scripts/run_poc.sh 2   # диалоги, тесты защиты, обновление индекса, пробелы, golden set
```

## Запуск в Docker

```bash
cp .env.example .env            # OPENAI_API_KEY, TELEGRAM_BOT_TOKEN, ALLOWED_USER_IDS
docker compose up -d --build    # updater строит индекс, затем стартует бот
docker compose logs -f bot
docker compose run --rm bot python -m app.cli "Кто командует Grey Cavalcade?"
docker compose run --rm updater python scripts/update_index.py   # обновить индекс вручную
```

- **FAISS** — библиотека внутри процесса бота, а не отдельный сервер. Индекс лежит в общем томе `./index`.
- **`updater`** строит индекс при первом запуске, затем обновляет его каждый день в 06:00 (Europe/Helsinki).
- **`bot`** подхватывает новую версию индекса без перезапуска.

## Подготовка базы знаний (уже выполнена, результат в репозитории)

```bash
bash scripts/fetch_wiki.sh                  # скачать страницы вики (curl)
python scripts/fetch_wiki.py --offline      # очистить HTML → data/raw/
python scripts/replace_terms.py             # заменить термины → knowledge_base/
python scripts/replace_terms.py --check     # следов исходного мира: 0
```

Подготовке базы нужны ещё `requests`, `beautifulsoup4`, `wordfreq`: `pip install -r requirements-kb.txt`.

## Источник текстов и лицензия

- **Источник:** The Witcher Wiki (`witcher.fandom.com`). Тексты Fandom распространяются по лицензии [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/).
- **Список страниц со ссылками:** `data/raw/_sources.json`; документ `harrowgate.md` получен из страницы [Oxenfurt](https://witcher.fandom.com/wiki/Oxenfurt).
- **Что изменено:** вырезана разметка и разделы про игры и адаптации, тексты сокращены, имена и термины заменены по словарю `terms_map.json`.
- **Производные тексты** (`data/raw/`, `data/incoming/`, `data/removed/`, `knowledge_base/`) распространяются на тех же условиях CC BY-SA 3.0.

## Настройки (.env)

| Переменная | По умолчанию | Что задаёт |
|---|---|---|
| `OPENAI_API_KEY` | — | ключ OpenAI |
| `OPENAI_BASE_URL` | — | для проекта с регионом Europe: `https://eu.api.openai.com/v1` |
| `OPENAI_MODEL` | `gpt-6-luna` | LLM |
| `EMBEDDING_MODEL` | `text-embedding-3-small` | эмбеддинги |
| `TELEGRAM_BOT_TOKEN` | — | токен бота от @BotFather |
| `ALLOWED_USER_IDS` | пусто (все) | кому бот отвечает |
| `GUARDS` | `on` | слои защиты: `on`, `off`, `prompt_only`, `sanitize_only`, `filter_only`, `output_only` |
| `TOP_K` | `5` | сколько чанков в промпт |
| `MAX_CHUNKS_PER_SOURCE` | `2` | не больше стольких чанков из одного документа |
| `MIN_SCORE` | `0.45` | порог косинусной близости: ниже — чанк не используется |
