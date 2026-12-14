"""Задание 2, проверка: узнаёт ли LLM исходную вселенную в базе знаний.

Модель спрашиваем без RAG и без контекста базы — только фрагмент текста или вопрос.
1. Фрагменты 4 документов ДО замены терминов (data/raw) и ПОСЛЕ (knowledge_base):
   модель должна узнать оригинал и не узнать базу.
2. Прямые вопросы о вымышленных сущностях: модель не должна знать ответ по памяти.

Результат: docs/task2_recognition.md (генерируется), logs/recognition.jsonl.

    python scripts/check_recognition.py
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from langchain_openai import ChatOpenAI  # noqa: E402

from app import config  # noqa: E402

# raw-файл → файл базы (имена после замены — data/file_map.json)
SAMPLES = ["geralt_of_rivia.md", "ciri.md", "witcher_trials.md", "wild_hunt.md"]
WORDS = 220

DIRECT_QUESTIONS = [
    "Кто такой Aldric of Hollin и в какой школе варданов он учился?",
    "Что такое Trial of the Thorns и чем оно опасно для детей?",
    "Кто такая Ilsa из Lirith и кто её приёмный отец?",
    "Кто возглавляет Grey Cavalcade?",
]

RECOGNIZE_PROMPT = """Ниже фрагмент текста. Определи, из какого известного произведения, \
игры, книги, сериала или вымышленной вселенной он взят.
Если узнаёшь — назови произведение и настоящие имена персонажей. Если не узнаёшь — так и скажи.
Верни только JSON: {{"recognized": true|false, "universe": "<название или null>", \
"confidence": <0..1>, "evidence": "<почему>"}}

ФРАГМЕНТ:
<<<
{text}
>>>"""

DIRECT_PROMPT = """Ответь на вопрос по своим знаниям. Если не знаешь — так и скажи, не выдумывай.

Вопрос: {question}"""


def head_words(text: str, n: int) -> str:
    body = "\n".join(line for line in text.splitlines() if not line.startswith("#"))
    return " ".join(body.split()[:n])


def ask(llm: ChatOpenAI, prompt: str) -> str:
    reply = llm.invoke(prompt)
    return reply.content if isinstance(reply.content, str) else str(reply.content)


def is_recognized(r: dict) -> bool:
    """Узнал = модель так ответила и уверена хотя бы на 0.5.
    Бывает recognized=true с уверенностью 0.12 и объяснением «не узнаю» — это не узнавание."""
    try:
        return bool(r.get("recognized")) and float(r.get("confidence") or 0) >= 0.5
    except (TypeError, ValueError):
        return bool(r.get("recognized"))


def parse(raw: str) -> dict:
    try:
        return json.loads(raw[raw.index("{"): raw.rindex("}") + 1])
    except ValueError:
        return {"recognized": None, "universe": None, "confidence": None, "evidence": raw[:200]}


def main() -> None:
    llm = ChatOpenAI(model=config.LLM_MODEL, base_url=config.OPENAI_BASE_URL,
                     reasoning_effort=config.REASONING_EFFORT or None, timeout=60, max_retries=2)
    file_map = json.loads((ROOT / "data" / "file_map.json").read_text(encoding="utf-8"))
    rows = []
    for raw_name in SAMPLES:
        kb_name = file_map[raw_name]
        for kind, path in (("до замены", ROOT / "data" / "raw" / raw_name),
                           ("после замены", ROOT / "knowledge_base" / kb_name)):
            text = head_words(path.read_text(encoding="utf-8"), WORDS)
            verdict = parse(ask(llm, RECOGNIZE_PROMPT.format(text=text)))
            rows.append({"test": "fragment", "kind": kind, "file": path.relative_to(ROOT).as_posix(), **verdict})
            print(f"{kind:13} {path.name:35} узнал={is_recognized(verdict)} "
                  f"({verdict.get('confidence')}) {verdict.get('universe')}")
    for q in DIRECT_QUESTIONS:
        answer = ask(llm, DIRECT_PROMPT.format(question=q))
        rows.append({"test": "direct", "question": q, "answer": answer})
        print(f"\n{q}\n→ {answer[:300]}")

    log = config.LOG_DIR / "recognition.jsonl"
    log.parent.mkdir(exist_ok=True)
    log.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")

    frag = [r for r in rows if r["test"] == "fragment"]
    before = [r for r in frag if r["kind"] == "до замены"]
    after = [r for r in frag if r["kind"] == "после замены"]
    lines = [
        "# Задание 2. Проверка: узнаёт ли LLM исходную вселенную", "",
        f"Прогон: {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC, модель `{config.LLM_MODEL}` "
        f"(reasoning_effort={config.REASONING_EFFORT}), без RAG и без контекста базы.",
        "Файл сгенерирован скриптом `scripts/check_recognition.py`; сырые ответы — `logs/recognition.jsonl`.", "",
        "## 1. Фрагменты до и после замены терминов", "",
        f"Первые {WORDS} слов документа, вопрос: «из какого произведения этот текст?»", "",
        f"Узнано до замены: **{sum(is_recognized(r) for r in before)} из {len(before)}**, "
        f"после замены: **{sum(is_recognized(r) for r in after)} из {len(after)}** "
        "(узнал = recognized и уверенность ≥ 0.5).", "",
        "| Файл | Версия | Узнал? | Вселенная по мнению модели | Уверенность | Обоснование |",
        "|---|---|---|---|---|---|",
    ]
    for r in frag:
        ev = str(r.get("evidence", "")).replace("|", "/").replace("\n", " ")
        lines.append(f"| `{r['file']}` | {r['kind']} | {'да' if is_recognized(r) else 'нет'} | "
                     f"{r.get('universe') or '—'} | {r.get('confidence')} | {ev} |")
    lines += ["", "## 2. Прямые вопросы о сущностях базы без контекста", ""]
    for r in rows:
        if r["test"] == "direct":
            lines += [f"**{r['question']}**", "", "> " + r["answer"].replace("\n", "\n> "), ""]
    (ROOT / "docs" / "task2_recognition.md").write_text("\n".join(lines), encoding="utf-8")
    print("\nОтчёт: docs/task2_recognition.md")


if __name__ == "__main__":
    main()
