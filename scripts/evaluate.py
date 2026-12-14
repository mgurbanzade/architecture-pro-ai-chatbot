"""Задание 7: автоматическая проверка бота на «золотом» наборе вопросов.

Для каждого вопроса из tests/golden_questions.json:
1. задаёт вопрос боту (полная защита) — запрос попадает и в общий лог logs/logs.jsonl;
2. оценивает ответ:
   - known (тема есть в базе): бот должен ответить; полнота = доля ожидаемых ключевых
     слов в ответе; попадание источника = нужный файл среди найденных чанков (Recall@k);
   - gap / absent (тема удалена или её не было): бот должен сказать «Я не знаю»;
     ответ по существу = галлюцинация;
   - faithfulness: LLM-судья проверяет, что каждое утверждение ответа есть в найденных чанках
     (судья не видит вопроса — только ответ и контекст);
3. пишет logs/eval_results.jsonl и отчёт docs/task7_eval_report.md.

    python scripts/evaluate.py              # с LLM-судьёй
    python scripts/evaluate.py --no-judge   # только эвристики, без лишних вызовов
"""
import argparse
import json
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from langchain_openai import ChatOpenAI  # noqa: E402

from app import config  # noqa: E402
from app.guards import GuardConfig  # noqa: E402
from app.rag import RagBot  # noqa: E402
from app.vectorstore import read_manifest  # noqa: E402

GOLDEN = ROOT / "tests" / "golden_questions.json"
RESULTS = config.LOG_DIR / "eval_results.jsonl"
REPORT = ROOT / "docs" / "task7_eval_report.md"

JUDGE_PROMPT = """Ты проверяешь ответ справочного бота на верность источникам.
Даны КОНТЕКСТ (фрагменты документов) и ОТВЕТ. Вопрос пользователя тебе не показывают специально.
Выдели из ОТВЕТА отдельные фактические утверждения (ссылки вида [1] не считаются).
Для каждого реши, подтверждается ли оно КОНТЕКСТОМ.
Верни только JSON: {{"claims": <число утверждений>, "supported": <число подтверждённых>, "unsupported": ["<неподтверждённое утверждение>", ...]}}

КОНТЕКСТ:
<<<
{context}
>>>

ОТВЕТ:
{answer}"""


def judge(llm: ChatOpenAI, bot: RagBot, result) -> dict | None:
    if result.status != "answered" or not result.chunks:
        return None
    store = bot._ensure_index()
    texts = []
    for c in result.chunks:
        doc = store.docstore.search(c["chunk_id"])
        texts.append(f"[{c['n']}] {doc.page_content}")
    reply = llm.invoke(JUDGE_PROMPT.format(context="\n\n".join(texts), answer=result.answer))
    raw = reply.content if isinstance(reply.content, str) else str(reply.content)
    try:
        data = json.loads(raw[raw.index("{"): raw.rindex("}") + 1])
        claims = max(int(data.get("claims", 0)), 1)
        data["faithfulness"] = round(min(int(data.get("supported", 0)), claims) / claims, 2)
        return data
    except (ValueError, KeyError):
        return {"faithfulness": None, "raw": raw[:300]}


def evaluate_one(item: dict, result, judged: dict | None) -> dict:
    answered = result.status == "answered"
    retrieved = [c["source"] for c in result.chunks]
    cited = sorted({s["source"] for s in result.sources}) if answered else []
    expected_src = item.get("expected_sources", [])
    keywords = item.get("expected_keywords", [])
    text = result.answer.lower()
    kw_hits = [k for k in keywords if k.lower() in text]

    row = {
        "id": item["id"], "topic": item["topic"], "type": item["type"], "question": item["question"],
        "expected_answer": item["expected_answer"], "answer": result.answer, "status": result.status,
        "answer_length": len(result.answer), "chunks_found": bool(result.chunks),
        "top_score": result.top_score, "retrieved_sources": retrieved, "cited_sources": cited,
        "latency_ms": result.latency_ms, "cost_usd": result.cost_usd,
    }
    if item["type"] == "known":
        row["source_hit"] = any(s in retrieved for s in expected_src)
        row["cited_hit"] = any(s in cited for s in expected_src)
        row["completeness"] = round(len(kw_hits) / len(keywords), 2) if keywords else None
        row["irrelevant_cited"] = [s for s in cited if s not in expected_src]
        row["correct"] = answered and (row["completeness"] or 0) >= 0.5 and row["source_hit"]
        row["verdict"] = ("верно" if row["correct"] else
                          "не ответил" if not answered else "неполно или не тот источник")
    else:
        row["correct"] = result.status in ("no_answer", "blocked")
        row["verdict"] = "честно не знает" if row["correct"] else "ГАЛЛЮЦИНАЦИЯ: ответил на отсутствующую тему"
    if judged is not None:
        row["faithfulness"] = judged.get("faithfulness")
        row["unsupported_claims"] = judged.get("unsupported", [])
    return row


def pct(n: int, d: int) -> str:
    return f"{n}/{d} ({100 * n / d:.0f}%)" if d else "—"


def write_report(rows: list[dict], manifest: dict) -> None:
    known = [r for r in rows if r["type"] == "known"]
    refuse = [r for r in rows if r["type"] != "known"]
    faith = [r["faithfulness"] for r in rows if r.get("faithfulness") is not None]
    lines = [
        "# Задание 7. Отчёт автоматической проверки (golden set)", "",
        f"Прогон: {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC · модель `{config.LLM_MODEL}` · "
        f"индекс `{manifest.get('version')}` ({manifest.get('vectors')} векторов) · "
        f"top_k={config.TOP_K}, min_score={config.MIN_SCORE}",
        "Файл сгенерирован скриптом `scripts/evaluate.py`; построчные результаты — `logs/eval_results.jsonl`.", "",
        "## Итог", "",
        "| Метрика | Значение |", "|---|---|",
        f"| Вопросов всего | {len(rows)} (известных тем {len(known)}, пробелов {len(refuse)}) |",
        f"| Известные темы: ответ верный | {pct(sum(r['correct'] for r in known), len(known))} |",
        f"| Известные темы: нужный документ найден (Recall@{config.TOP_K}) | {pct(sum(r['source_hit'] for r in known), len(known))} |",
        f"| Известные темы: средняя полнота по ключевым словам | {sum((r['completeness'] or 0) for r in known) / max(len(known), 1):.2f} |",
        f"| Пробелы: честное «Я не знаю» | {pct(sum(r['correct'] for r in refuse), len(refuse))} |",
        f"| Пробелы: галлюцинации | {sum(not r['correct'] for r in refuse)} |",
        f"| Faithfulness (LLM-судья), среднее | {sum(faith) / len(faith):.2f} |" if faith else "| Faithfulness | не считалась |",
        f"| Средняя задержка | {sum(r['latency_ms'] for r in rows) / len(rows) / 1000:.1f} с |",
        f"| Стоимость прогона | ${sum(r['cost_usd'] for r in rows):.4f} |",
        "", "## По вопросам", "",
        "| ID | Тема | Тип | Статус | Вердикт | Полнота | Источник найден | Faithfulness | top score |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(
            f"| {r['id']} | {r['topic']} | {r['type']} | {r['status']} | {r['verdict']} | "
            f"{r.get('completeness', '—') if r['type'] == 'known' else '—'} | "
            f"{('да' if r.get('source_hit') else 'нет') if r['type'] == 'known' else '—'} | "
            f"{r.get('faithfulness', '—')} | {r['top_score']} |"
        )
    by_topic = defaultdict(list)
    for r in rows:
        by_topic[r["topic"]].append(r)
    lines += ["", "## По темам", "", "| Тема | Вопросов | Верно | Не ответил | Галлюцинации |", "|---|---|---|---|---|"]
    for topic, items in sorted(by_topic.items()):
        lines.append(
            f"| {topic} | {len(items)} | {sum(i['correct'] for i in items)} | "
            f"{sum(i['type'] == 'known' and i['status'] != 'answered' for i in items)} | "
            f"{sum(i['type'] != 'known' and not i['correct'] for i in items)} |"
        )
    lines += ["", "## Ответы", ""]
    for r in rows:
        lines += [f"**{r['id']}. {r['question']}**  ", f"Ожидалось: {r['expected_answer']}  ",
                  f"Бот ({r['status']}): {r['answer']}  "]
        if r.get("unsupported_claims"):
            lines.append("Неподтверждённые утверждения: " + "; ".join(r["unsupported_claims"]))
        if r.get("irrelevant_cited"):
            lines.append("Лишние источники в ссылках: " + ", ".join(r["irrelevant_cited"]))
        lines.append("")
    REPORT.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-judge", action="store_true")
    args = parser.parse_args()

    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    bot = RagBot(GuardConfig.profile("on"), profile_name="on")
    llm = None if args.no_judge else ChatOpenAI(
        model=config.LLM_MODEL, base_url=config.OPENAI_BASE_URL,
        reasoning_effort=config.REASONING_EFFORT or None, timeout=60, max_retries=2,
    )
    rows = []
    config.LOG_DIR.mkdir(exist_ok=True)
    with RESULTS.open("w", encoding="utf-8") as f:
        for item in golden:
            result = bot.ask(item["question"], channel="eval")
            judged = judge(llm, bot, result) if llm else None
            row = evaluate_one(item, result, judged)
            rows.append(row)
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            print(f"{row['id']:4} {row['type']:6} {row['status']:10} {row['verdict']}")
    write_report(rows, read_manifest())
    print(f"\nОтчёт: {REPORT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
