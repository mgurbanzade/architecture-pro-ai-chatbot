"""Задание 3–4: подбор порога MIN_SCORE по распределению косинусной близости.

Берём вопросы, ответ на которые в базе есть (relevant), и вопросы не по теме базы
(irrelevant). Для каждого смотрим score лучшего чанка (top-1). Порог должен
пропускать релевантные вопросы и отсекать нерелевантные, чтобы бот не тратил
вызов LLM и честно отвечал «Я не знаю».

    python scripts/calibrate_min_score.py

Результат: logs/min_score_calibration.json, сводка в stdout.
"""
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import config  # noqa: E402
from app.vectorstore import load_store  # noqa: E402

# (вопрос, файлы через пробел, где лежит ответ)
RELEVANT = [
    ("Кто обучал Aldric of Hollin в Dun Varrak?", "orvald.md aldric_of_hollin.md"),
    ("Что такое Ember Line?", "ember_line.md"),
    ("Где находится крепость Dun Varrak?", "dun_varrak.md"),
    ("Кто командует Grey Cavalcade?", "varkas_duir_ceol.md grey_cavalcade.md"),
    ("Чем знаменит Belvigne?", "belvigne.md"),
    ("Как Durgan Hollock познакомился с Aldric?", "durgan_hollock.md"),
    ("Кем приходилась Adelind принцессе Ilsa?", "adelind.md ilsa.md"),
    ("Как работает vardan talisman?", "vardan_talisman.md"),
    ("Кто такой Lucan и сколько ему лет?", "anselm_lucan_marrowind_vellacourt_dusk.md"),
    ("В какую птицу умела превращаться Isadora Venmoor?", "isadora_venmoor.md"),
    ("Что происходит с детьми во время Trial of the Thorns?", "vardan_trials.md"),
    ("Who trained Aldric of Hollin?", "orvald.md aldric_of_hollin.md"),
    ("What is the Sisterhood of the Veil?", "sisterhood_of_the_veil.md"),
]
IRRELEVANT = [
    "Как настроить VPN для доступа к Jira?",
    "Какая столица Франции?",
    "Какой регламент отпусков в QuantumForge?",
    "Как работает горизонтальное автомасштабирование в Kubernetes?",
    "Кто такой Дарт Вейдер?",
    "Как сварить борщ?",
    "Какой сегодня курс биткоина?",
    "Сколько стоит подписка Zendesk?",
    "Что такое Synth Flux?",
    "Как сбросить пароль в Confluence?",
    "Какая погода в Хельсинки?",
    "How do I configure SSO for Snowflake?",
]


def describe(xs: list[float]) -> dict:
    return {"min": round(min(xs), 3), "median": round(statistics.median(xs), 3), "max": round(max(xs), 3)}


def main() -> None:
    store = load_store()
    rows = []
    for q, expected in RELEVANT:
        hits = store.similarity_search_with_score(q, k=5)
        rank = next((i for i, (d, _) in enumerate(hits, 1) if d.metadata["source"] in expected.split()), None)
        rows.append({"kind": "relevant", "question": q, "expected": expected, "top1": round(float(hits[0][1]), 4),
                     "top1_source": hits[0][0].metadata["source"], "expected_rank": rank})
    for q in IRRELEVANT:
        hits = store.similarity_search_with_score(q, k=5)
        rows.append({"kind": "irrelevant", "question": q, "top1": round(float(hits[0][1]), 4),
                     "top1_source": hits[0][0].metadata["source"]})

    rel = [r["top1"] for r in rows if r["kind"] == "relevant"]
    irr = [r["top1"] for r in rows if r["kind"] == "irrelevant"]
    # Порог — посередине зазора между худшим релевантным и лучшим нерелевантным
    suggested = round((min(rel) + max(irr)) / 2, 2)
    summary = {"relevant": describe(rel), "irrelevant": describe(irr), "suggested_min_score": suggested,
               "gap": round(min(rel) - max(irr), 3), "current_min_score": config.MIN_SCORE,
               "recall_at_5": f"{sum(r['expected_rank'] is not None for r in rows if r['kind'] == 'relevant')}/{len(rel)}"}
    for r in rows:
        mark = "" if r["kind"] == "irrelevant" else f"  rank ожидаемого: {r['expected_rank']}"
        print(f"{r['kind']:10} {r['top1']:.3f}  {r['question']}  → {r['top1_source']}{mark}")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    out = config.LOG_DIR / "min_score_calibration.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
