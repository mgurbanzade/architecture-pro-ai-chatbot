# Задание 6. Автоматическое ежедневное обновление базы знаний

## 1. Источник данных

- **В PoC** источник — папка `knowledge_base/`. В Docker она смонтирована в сервис `updater` только для чтения.
- **В продуктиве** в эту же папку (или в S3-бакет, смонтированный как том) новые документы кладёт синхронизация: `git pull` монорепозитория с Markdown и ADR, экспорт Confluence, выгрузка PDF.
- **Как подхватываются новые файлы:**
  - скрипт сравнивает sha256 каждого файла с манифестом последней версии индекса;
  - так находятся новые, изменённые и удалённые файлы;
  - метки времени файлов не используются: при копировании они ненадёжны.

## 2. Скрипт обновления — `scripts/update_index.py`

1. **Сканирование источника и diff с `index/manifest.json`** → `added`, `changed`, `removed`.
2. **Удаление устаревших чанков:** чанки изменённых и удалённых файлов удаляются из FAISS по `chunk_id`.
3. **Нарезка** новых и изменённых файлов на чанки — тем же кодом, что и в Задании 3 (`app/kb.py`, 200 слов, перекрытие 40). Подозрительные чанки помечаются (`risks`) и выводятся в лог как `WARNING`.
4. **Эмбеддинги** новых чанков (`text-embedding-3-small`) и добавление их в FAISS.
5. **Атомарное сохранение:**
   - новая версия пишется в `index/.staging/`, затем файлы подменяются через `os.replace`;
   - `manifest.json` подменяется последним;
   - бот сравнивает версию манифеста перед каждым запросом и перечитывает индекс без перезапуска;
   - если обновление упало на середине, бот продолжает работать на старой версии.
6. **Лог** — одна JSON-строка на запуск в `logs/update_index.log` и строка-итог в stdout.

Защита от двойного запуска — блокировка `logs/update_index.lock`: второй экземпляр сразу выходит. Если индекса ещё нет, скрипт строит его с нуля.

```bash
python scripts/update_index.py                 # обновить
python scripts/update_index.py --dry-run       # только показать изменения
python scripts/update_index.py --source /data/inbox
```

## 3. Периодический запуск

| Вариант | Как запускается | Когда |
|---|---|---|
| **Docker Compose (основной)** | сервис `updater` в `docker-compose.yml` → `scripts/scheduler.py` | каждый день в 06:00 по `TZ=Europe/Helsinki` (`UPDATE_AT`), до начала рабочего дня. При первом старте контейнера индекс строится сразу; `bot` ждёт healthcheck `updater` (есть `manifest.json`) |
| cron на хосте | `crontab.example`: `0 6 * * * cd /path/to/Sprint_7 && docker compose run --rm updater python scripts/update_index.py >> logs/cron.log 2>&1` | каждый день в 06:00 |
| Kubernetes (продуктив) | CronJob `schedule: "0 6 * * *"`, `concurrencyPolicy: Forbid`, индекс — в S3 | каждый день в 06:00 |

**Что происходит при ошибке:**

- **3 повтора** с паузами 30 → 60 → 120 с — переживает кратковременный сбой API OpenAI или сети.
- **Если все попытки упали:**
  - старый индекс остаётся рабочим, потому что новая версия не подменяет его, пока не записана целиком;
  - в лог пишется `"status": "error"` с текстом ошибки;
  - скрипт выходит с кодом 1.
- **Мониторинг:**
  - в PoC — код выхода и `logs/update_index.log`;
  - в продуктиве — алерт на `status=error` или на отсутствие записи за сутки (Prometheus и Loki из спринта 6).

## 4. Проверка: добавлен новый документ

Новый документ `harrowgate.md` (университетский город, страница той же вики, прошедшая ту же очистку и замену терминов) лежал в `data/incoming/`. Его скопировали в `knowledge_base/` и запустили обновление (`logs/poc_update_add.txt`):

```
index updated at 2026-12-14 10:37 UTC: 1 files added, 0 changed, 0 removed; +1 / -0 chunks; 270 vectors, 1874 KB; 0 errors
```

Бот сразу отвечает по новому документу:

```
Вопрос> Кто жил на месте Harrowgate до прихода людей?
Рассуждение:
1. В [1] сказано, что до прихода людей эту местность населяли sidhari.
2. Люди прибыли во время First Landing, после чего sidhari покинули это место.
Ответ: До прихода людей на месте Harrowgate жили sidhari [1].
Источники: [1] Harrowgate — Обзор (harrowgate.md, score 0.5651)
```

Второй запуск — после удаления сущностей в Задании 7. Удалённые и изменённые файлы обработаны:

```
index updated at 2026-12-14 10:37 UTC: 0 files added, 4 changed, 3 removed; +34 / -59 chunks; 245 vectors, 1703 KB; 0 errors
```

## 5. Пример лога

`logs/update_index.log`, одна строка на запуск:

```json
{"event": "index_update", "started_at": "2026-12-14T10:37:45+00:00", "source": "knowledge_base", "dry_run": false,
 "errors": [], "files_added": ["harrowgate.md"], "files_changed": [], "files_removed": [],
 "chunks_added": 1, "chunks_removed": 0, "risky_chunks": [], "vectors_total": 270,
 "index_version": "20261214T103745940388Z", "finished_at": "2026-12-14T10:37:45+00:00",
 "duration_s": 0.3, "index_size_bytes": 1919148, "status": "ok"}
```

Поля из задания:

- время запуска и завершения — `started_at`, `finished_at`;
- число новых чанков — `chunks_added`;
- размер итогового индекса — `vectors_total`, `index_size_bytes`;
- ошибки — `errors`, `status`.

## 6. Архитектура

![Обновление индекса](diagrams/task6_update_pipeline.png)

Исходник: [`diagrams/task6_update_pipeline.puml`](diagrams/task6_update_pipeline.puml).

Поток данных на диаграмме: источник `./knowledge_base` → `scheduler.py` в 06:00 → `update_index.py`: diff → чанки → эмбеддинги OpenAI → атомарная запись в общий том `./index` → бот подхватывает новую версию. Логи — `./logs/update_index.log`.
