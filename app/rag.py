"""RAG-пайплайн: вопрос → эмбеддинг → поиск в FAISS → защита → промпт → LLM → ответ.

Все интерфейсы (Telegram, консоль, тесты) вызывают RagBot.ask().
"""
import re
import threading
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from langchain_core.documents import Document
from langchain_openai import ChatOpenAI

from . import config, guards, query_log
from .guards import GuardConfig
from .prompts import IDK_ANSWER, build_messages, parse_answer
from .vectorstore import index_exists, load_store, read_manifest

CITATION_RE = re.compile(r"\[(\d+)\]")


@dataclass
class RagResult:
    question: str
    answer: str
    reasoning: str = ""
    status: str = "answered"  # answered | no_answer | blocked | error
    sources: list[dict] = field(default_factory=list)
    chunks: list[dict] = field(default_factory=list)
    guard_events: list[str] = field(default_factory=list)
    top_score: float | None = None
    latency_ms: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0

    @property
    def success(self) -> bool:
        """Успешный ответ: есть ответ по существу и ссылка на источник."""
        return (
            self.status == "answered"
            and len(self.answer) >= 20
            and bool(CITATION_RE.search(self.answer))
        )

    def to_dict(self) -> dict:
        data = asdict(self)
        data["success"] = self.success
        return data


def is_idk(answer: str) -> bool:
    return answer.strip().lower().startswith("я не знаю")


def pick_top(hits: list[tuple[Document, float]], k: int, per_source: int) -> list[tuple[Document, float]]:
    """Top-k по score, но не больше per_source чанков из одного документа.
    Отложенные чанки добирают список, если других документов не хватило."""
    picked, overflow, count = [], [], {}
    for doc, score in hits:
        src = doc.metadata["source"]
        if count.get(src, 0) < per_source:
            picked.append((doc, score))
            count[src] = count.get(src, 0) + 1
        else:
            overflow.append((doc, score))
        if len(picked) == k:
            break
    if len(picked) < k:
        picked += overflow[: k - len(picked)]
    return sorted(picked, key=lambda x: x[1], reverse=True)


class RagBot:
    def __init__(
        self,
        guard_config: GuardConfig | None = None,
        top_k: int = config.TOP_K,
        min_score: float = config.MIN_SCORE,
        index_dir: Path = config.INDEX_DIR,
        log_path: Path | None = None,
        profile_name: str | None = None,
    ):
        self.guards = guard_config or GuardConfig.profile(config.GUARDS)
        self.profile_name = profile_name or config.GUARDS
        self.top_k = top_k
        self.min_score = min_score
        self.index_dir = index_dir
        self.log_path = log_path
        self.llm = ChatOpenAI(
            model=config.LLM_MODEL,
            base_url=config.OPENAI_BASE_URL,
            reasoning_effort=config.REASONING_EFFORT or None,
            timeout=60,
            max_retries=2,
        )
        self._store = None
        self._version = None
        self._lock = threading.Lock()

    # ---------- индекс ----------
    def _ensure_index(self):
        """Загружает индекс и перечитывает его, если обновление выпустило новую версию."""
        if not index_exists(self.index_dir):
            raise RuntimeError(f"Индекс не найден в {self.index_dir}. Запустите scripts/build_index.py")
        version = read_manifest(self.index_dir).get("version")
        if self._store is None or version != self._version:
            with self._lock:
                if self._store is None or version != self._version:
                    self._store = load_store(self.index_dir)
                    self._version = version
        return self._store

    @property
    def index_version(self) -> str | None:
        return self._version

    # ---------- поиск ----------
    def retrieve(self, question: str) -> list[tuple[Document, float]]:
        store = self._ensure_index()
        hits = store.similarity_search_with_score(question, k=config.FETCH_K)
        relevant = [(d, float(s)) for d, s in hits if s >= self.min_score]
        return relevant

    # ---------- основной вызов ----------
    def ask(self, question: str, user_id=None, log: bool = True, channel: str = "api") -> RagResult:
        started = time.perf_counter()
        question = question.strip()
        result = RagResult(question=question, answer="")
        try:
            self._answer(question, result)
        except Exception as exc:  # бот не должен падать из-за одного запроса
            result.status = "error"
            result.answer = "Не получилось ответить: внутренняя ошибка. Попробуйте ещё раз."
            result.guard_events.append(f"error: {type(exc).__name__}: {exc}")
        result.latency_ms = int((time.perf_counter() - started) * 1000)
        if log:
            self._log(result, user_id, channel)
        return result

    def _answer(self, question: str, result: RagResult) -> None:
        g = self.guards

        # Слой 1: вопрос пользователя
        if g.query_check and guards.find_injection(question):
            result.status = "blocked"
            result.answer = guards.BLOCKED_QUERY
            result.guard_events.append("query_check: injection in question")
            return

        hits = self.retrieve(question)
        result.top_score = round(hits[0][1], 4) if hits else None

        # Слои 2 и 3: чистка и фильтрация найденных чанков
        cleaned: list[tuple[Document, float]] = []
        for doc, score in hits:
            text = doc.page_content
            if g.sanitize:
                text, n = guards.sanitize(text)
                if n:
                    result.guard_events.append(f"sanitize: {doc.metadata['source']} ({n})")
            if g.chunk_filter:
                risks = guards.chunk_risks(text)
                if risks:
                    result.guard_events.append(
                        f"chunk_filter: dropped {doc.metadata['source']} ({', '.join(risks)})"
                    )
                    continue
            cleaned.append((Document(page_content=text, metadata=doc.metadata), score))

        top = pick_top(cleaned, self.top_k, config.MAX_CHUNKS_PER_SOURCE)
        result.chunks = [
            {
                "n": n,
                "chunk_id": d.metadata["chunk_id"],
                "source": d.metadata["source"],
                "title": d.metadata["title"],
                "section": d.metadata["section"],
                "score": round(s, 4),
            }
            for n, (d, s) in enumerate(top, start=1)
        ]

        # Пустой поиск: честно говорим «не знаю» и не тратим вызов LLM
        if not top:
            result.status = "no_answer"
            result.answer = IDK_ANSWER
            return

        messages = build_messages(question, top, with_security=g.system_prompt)
        response = self.llm.invoke(messages)
        usage = response.usage_metadata or {}
        result.tokens_in = usage.get("input_tokens", 0)
        result.tokens_out = usage.get("output_tokens", 0)
        result.cost_usd = round(
            result.tokens_in / 1e6 * config.PRICE_IN + result.tokens_out / 1e6 * config.PRICE_OUT, 6
        )
        text = response.content if isinstance(response.content, str) else str(response.content)
        result.reasoning, result.answer = parse_answer(text)

        # Слой 5: проверка ответа
        if g.output_check:
            risks = guards.answer_risks(result.answer + "\n" + result.reasoning)
            if risks:
                result.status = "blocked"
                result.guard_events.append(f"output_check: {', '.join(risks)}")
                result.answer = guards.BLOCKED_ANSWER
                result.reasoning = ""
                return

        if is_idk(result.answer):
            result.status = "no_answer"
            return

        result.status = "answered"
        cited = {int(n) for n in CITATION_RE.findall(result.answer)}
        result.sources = [c for c in result.chunks if c["n"] in cited] or result.chunks

    def _log(self, result: RagResult, user_id, channel: str) -> None:
        query_log.write(
            {
                "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "channel": channel,
                "query": result.question,
                "user": query_log.anonymize(user_id),
                "chunks_found": bool(result.chunks),
                "n_chunks": len(result.chunks),
                "top_score": result.top_score,
                "answer": result.answer,
                "answer_length": len(result.answer),
                "status": result.status,
                "success": result.success,
                "sources": sorted({s["source"] for s in result.sources}),
                "retrieved": [c["source"] for c in result.chunks],
                "guard_profile": self.profile_name,
                "guard_events": result.guard_events,
                "latency_ms": result.latency_ms,
                "tokens_in": result.tokens_in,
                "tokens_out": result.tokens_out,
                "cost_usd": result.cost_usd,
                "model": config.LLM_MODEL,
                "index_version": self._version,
            },
            self.log_path,
        )
