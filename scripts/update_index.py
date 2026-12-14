"""Задание 6: инкрементальное обновление индекса.

Источник — папка с документами (по умолчанию knowledge_base/). Новые файлы в неё
кладёт синхронизация из Git, S3 или Confluence; в PoC — человек или тест.

Что делает:
1. Сравнивает sha256 файлов с манифестом индекса → новые, изменённые, удалённые.
2. Чанки удалённых и изменённых файлов удаляет из FAISS по id.
3. Новые и изменённые файлы режет на чанки, считает эмбеддинги, добавляет в FAISS.
4. Сохраняет новую версию индекса атомарно; бот подхватывает её без перезапуска.
5. Пишет результат в logs/update_index.log (JSON Lines) и строку-итог в stdout.

При ошибке: до 3 попыток с паузой 30 → 60 → 120 с; если не вышло —
старый индекс остаётся рабочим, в лог пишется ошибка, код выхода 1.

    python scripts/update_index.py
    python scripts/update_index.py --source /data/inbox --dry-run
"""
import argparse
import fcntl
import json
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import config  # noqa: E402
from app.kb import file_sha256, list_kb_files, split_file  # noqa: E402
from app.vectorstore import (  # noqa: E402
    build_store, index_exists, index_size_bytes, load_store, read_manifest, save_store,
)

LOG_PATH = config.LOG_DIR / "update_index.log"
RETRY_DELAYS = (30, 60, 120)


def display_path(path: Path) -> str:
    """Путь для лога: относительно проекта, чтобы не светить домашнюю папку."""
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def now() -> datetime:
    return datetime.now(timezone.utc)


def diff_sources(source: Path, manifest: dict) -> dict:
    known = manifest.get("files", {})
    current = {p.relative_to(source).as_posix(): p for p in list_kb_files(source)}
    hashes = {rel: file_sha256(p) for rel, p in current.items()}
    return {
        "paths": current,
        "hashes": hashes,
        "added": sorted(set(current) - set(known)),
        "changed": sorted(r for r in set(current) & set(known) if hashes[r] != known[r]["sha256"]),
        "removed": sorted(set(known) - set(current)),
    }


def update(source: Path, dry_run: bool) -> dict:
    manifest = read_manifest() if index_exists() else {}
    d = diff_sources(source, manifest)
    report = {
        "files_added": d["added"], "files_changed": d["changed"], "files_removed": d["removed"],
        "chunks_added": 0, "chunks_removed": 0, "risky_chunks": [],
    }
    if dry_run or not (d["added"] or d["changed"] or d["removed"]) and manifest:
        report["vectors_total"] = manifest.get("vectors", 0)
        report["index_version"] = manifest.get("version")
        return report

    files = dict(manifest.get("files", {}))
    to_add = []
    for rel in d["added"] + d["changed"]:
        chunks = split_file(d["paths"][rel], source)
        to_add.extend(chunks)
        files[rel] = {"sha256": d["hashes"][rel], "chunk_ids": [c.metadata["chunk_id"] for c in chunks]}
        report["risky_chunks"] += [
            {"chunk_id": c.metadata["chunk_id"], "risks": c.metadata["risks"]}
            for c in chunks if c.metadata["risks"]
        ]

    if not manifest:  # индекса ещё нет — строим с нуля
        store = build_store(to_add)
    else:
        store = load_store()
        stale = []
        for rel in d["changed"] + d["removed"]:
            stale += manifest["files"][rel]["chunk_ids"]
            if rel in d["removed"]:
                files.pop(rel, None)
        if stale:
            store.delete(stale)
            report["chunks_removed"] = len(stale)
        if to_add:
            store.add_documents(to_add, ids=[c.metadata["chunk_id"] for c in to_add])
    report["chunks_added"] = len(to_add)

    new_manifest = save_store(store, {
        **{k: v for k, v in manifest.items() if k not in ("files", "version")},
        "updated_at": now().isoformat(timespec="seconds"),
        "files": files,
    })
    report["vectors_total"] = new_manifest["vectors"]
    report["index_version"] = new_manifest["version"]
    return report


def write_log(record: dict) -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=config.KB_DIR, help="папка-источник документов")
    parser.add_argument("--dry-run", action="store_true", help="только показать, что изменилось")
    parser.add_argument("--no-retry", action="store_true")
    args = parser.parse_args()

    config.LOG_DIR.mkdir(parents=True, exist_ok=True)
    lock = open(config.LOG_DIR / "update_index.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("Обновление уже идёт, выходим")
        return 0

    started = now()
    record = {"event": "index_update", "started_at": started.isoformat(timespec="seconds"),
              "source": display_path(args.source), "dry_run": args.dry_run, "errors": []}
    delays = () if args.no_retry else RETRY_DELAYS
    report = None
    for attempt in range(len(delays) + 1):
        try:
            report = update(args.source, args.dry_run)
            break
        except Exception as exc:
            record["errors"].append({"attempt": attempt + 1, "error": f"{type(exc).__name__}: {exc}",
                                     "trace": traceback.format_exc(limit=3)})
            if attempt < len(delays):
                time.sleep(delays[attempt])

    finished = now()
    record.update(report or {})
    record["finished_at"] = finished.isoformat(timespec="seconds")
    record["duration_s"] = round((finished - started).total_seconds(), 2)
    record["index_size_bytes"] = index_size_bytes() if index_exists() else 0
    record["status"] = "ok" if report is not None else "error"
    write_log(record)

    if report is None:
        print(f"index update FAILED at {finished:%Y-%m-%d %H:%M} UTC, "
              f"{len(record['errors'])} errors, previous index kept")
        return 1
    print(
        f"index updated at {finished:%Y-%m-%d %H:%M} UTC: "
        f"{len(report['files_added'])} files added, {len(report['files_changed'])} changed, "
        f"{len(report['files_removed'])} removed; +{report['chunks_added']} / -{report['chunks_removed']} chunks; "
        f"{report['vectors_total']} vectors, {record['index_size_bytes'] / 1024:.0f} KB; "
        f"{len(record['errors'])} errors"
    )
    for risky in report.get("risky_chunks", []):
        print(f"  WARNING: подозрительный чанк {risky['chunk_id']}: {', '.join(risky['risks'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
