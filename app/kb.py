"""Загрузка базы знаний и нарезка на чанки с метаданными."""
import hashlib
import re
from pathlib import Path

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from . import config
from .guards import chunk_risks

KB_SUFFIXES = {".md", ".txt"}
HEADING_RE = re.compile(r"^##\s+(.+)$", re.MULTILINE)


def word_count(text: str) -> int:
    return len(text.split())


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def list_kb_files(kb_dir: Path = config.KB_DIR) -> list[Path]:
    """Документы базы: *.md и *.txt; служебные файлы (README, _*) пропускаем."""
    return sorted(
        p
        for p in kb_dir.rglob("*")
        if p.is_file()
        and p.suffix in KB_SUFFIXES
        and not p.name.startswith(("_", "."))
        and p.name.lower() != "readme.md"
    )


def parse_title(text: str, path: Path) -> str:
    first = text.lstrip().splitlines()[0] if text.strip() else ""
    if first.startswith("# "):
        return first[2:].strip()
    return path.stem.replace("_", " ").title()


def _splitter() -> RecursiveCharacterTextSplitter:
    return RecursiveCharacterTextSplitter(
        chunk_size=config.CHUNK_SIZE_WORDS,
        chunk_overlap=config.CHUNK_OVERLAP_WORDS,
        length_function=word_count,
        separators=["\n## ", "\n\n", "\n", ". ", " ", ""],
        keep_separator=True,
        add_start_index=True,
    )


def _section_at(headings: list[tuple[int, str]], pos: int) -> str:
    section = "Обзор"
    for start, name in headings:
        if start <= pos:
            section = name
        else:
            break
    return section


def split_file(path: Path, kb_dir: Path = config.KB_DIR) -> list[Document]:
    """Один файл → список чанков. Источник и позиция сохраняются в метаданных."""
    text = path.read_text(encoding="utf-8")
    title = parse_title(text, path)
    source = path.relative_to(kb_dir).as_posix()
    sha = file_sha256(path)
    headings = [(m.start(), m.group(1).strip()) for m in HEADING_RE.finditer(text)]

    chunks = _splitter().create_documents([text])
    docs = []
    for i, chunk in enumerate(chunks):
        body = chunk.page_content.strip()
        if not body or body == f"# {title}":
            continue
        start = chunk.metadata.get("start_index", 0)
        section = _section_at(headings, start)
        docs.append(
            Document(
                # Заголовок документа и раздела в тексте чанка улучшают поиск:
                # фрагмент «он родился…» без имени иначе теряет контекст
                page_content=f"{title} — {section}\n\n{body}",
                metadata={
                    "chunk_id": f"{source}#{len(docs)}",
                    "source": source,
                    "title": title,
                    "section": section,
                    "chunk_index": len(docs),
                    "start_char": start,
                    "words": word_count(body),
                    "doc_sha256": sha,
                    # Проверка на входе: подозрительный текст помечаем уже при индексации
                    "risks": chunk_risks(body),
                },
            )
        )
    return docs


def load_chunks(kb_dir: Path = config.KB_DIR) -> list[Document]:
    docs: list[Document] = []
    for path in list_kb_files(kb_dir):
        docs.extend(split_file(path, kb_dir))
    return docs
