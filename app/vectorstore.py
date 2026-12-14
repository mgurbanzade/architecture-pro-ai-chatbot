"""Работа с векторным индексом FAISS: эмбеддинги, сохранение, загрузка, манифест."""
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from langchain_community.vectorstores import FAISS
from langchain_community.vectorstores.utils import DistanceStrategy
from langchain_core.documents import Document
from langchain_openai import OpenAIEmbeddings

from . import config

INDEX_FILES = ("index.faiss", "index.pkl")
MANIFEST = "manifest.json"


def get_embeddings() -> OpenAIEmbeddings:
    # Чанки короче 8 191 токена, поэтому проверку длины через tiktoken отключаем:
    # она лишь качает словарь токенизатора и ничего не меняет
    return OpenAIEmbeddings(
        model=config.EMBEDDING_MODEL,
        base_url=config.OPENAI_BASE_URL,
        check_embedding_ctx_length=False,
        chunk_size=256,
        max_retries=5,
    )


def build_store(docs: list[Document]) -> FAISS:
    # Эмбеддинги OpenAI нормированы к длине 1, поэтому скалярное произведение
    # (IndexFlatIP) равно косинусной близости: 1 — тот же смысл, 0 — не связано
    return FAISS.from_documents(
        docs,
        get_embeddings(),
        ids=[d.metadata["chunk_id"] for d in docs],
        distance_strategy=DistanceStrategy.MAX_INNER_PRODUCT,
    )


def load_store(index_dir: Path = config.INDEX_DIR) -> FAISS:
    # index.pkl — pickle; грузим только индекс, который собрали сами
    return FAISS.load_local(
        str(index_dir),
        get_embeddings(),
        allow_dangerous_deserialization=True,
        distance_strategy=DistanceStrategy.MAX_INNER_PRODUCT,
    )


def index_exists(index_dir: Path = config.INDEX_DIR) -> bool:
    return all((index_dir / f).exists() for f in INDEX_FILES + (MANIFEST,))


def read_manifest(index_dir: Path = config.INDEX_DIR) -> dict:
    path = index_dir / MANIFEST
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def index_size_bytes(index_dir: Path = config.INDEX_DIR) -> int:
    return sum((index_dir / f).stat().st_size for f in INDEX_FILES if (index_dir / f).exists())


def save_store(store: FAISS, manifest: dict, index_dir: Path = config.INDEX_DIR) -> dict:
    """Атомарное сохранение: пишем во временную папку и подменяем файлы.

    Манифест подменяется последним: бот перечитывает индекс, только когда
    видит новую версию манифеста, и к этому моменту оба файла индекса уже новые.
    """
    index_dir.mkdir(parents=True, exist_ok=True)
    staging = index_dir / ".staging"
    staging.mkdir(exist_ok=True)
    store.save_local(str(staging))

    manifest = dict(manifest)
    manifest["version"] = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    manifest["vectors"] = int(store.index.ntotal)
    manifest["dimension"] = int(store.index.d)
    manifest["embedding_model"] = config.EMBEDDING_MODEL
    (staging / MANIFEST).write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    for name in INDEX_FILES + (MANIFEST,):
        os.replace(staging / name, index_dir / name)
    return manifest
