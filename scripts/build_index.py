"""Задание 3: построить векторный индекс FAISS по базе знаний с нуля.

    python scripts/build_index.py

Результат: index/index.faiss, index/index.pkl (docstore с текстами и метаданными),
index/manifest.json (версия, модель, файлы и их чанки — нужен для обновления в Задании 6).
"""
import json
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import config  # noqa: E402
from app.kb import file_sha256, list_kb_files, split_file  # noqa: E402
from app.vectorstore import build_store, index_size_bytes, save_store  # noqa: E402


def main() -> None:
    t0 = time.perf_counter()
    files = list_kb_files()
    docs, manifest_files = [], {}
    for path in files:
        chunks = split_file(path)
        docs.extend(chunks)
        manifest_files[path.relative_to(config.KB_DIR).as_posix()] = {
            "sha256": file_sha256(path),
            "chunk_ids": [d.metadata["chunk_id"] for d in chunks],
        }
    t_split = time.perf_counter() - t0
    if not docs:
        raise SystemExit(f"В {config.KB_DIR} нет документов")

    t1 = time.perf_counter()
    store = build_store(docs)
    t_embed = time.perf_counter() - t1

    manifest = save_store(
        store,
        {
            "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "chunk_size_words": config.CHUNK_SIZE_WORDS,
            "chunk_overlap_words": config.CHUNK_OVERLAP_WORDS,
            "files": manifest_files,
        },
    )
    words = [d.metadata["words"] for d in docs]
    stats = {
        "documents": len(files),
        "chunks": len(docs),
        "vectors": manifest["vectors"],
        "dimension": manifest["dimension"],
        "embedding_model": config.EMBEDDING_MODEL,
        "words_per_chunk": {"min": min(words), "avg": round(sum(words) / len(words)), "max": max(words)},
        "chunks_per_document_max": max(Counter(d.metadata["source"] for d in docs).values()),
        "split_seconds": round(t_split, 2),
        "embedding_and_index_seconds": round(t_embed, 2),
        "index_size_bytes": index_size_bytes(),
        "version": manifest["version"],
    }
    (config.INDEX_DIR / "build_stats.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
