"""Консольный интерфейс (REPL).

    python -m app.cli                      — диалог
    python -m app.cli "вопрос"             — один вопрос
    python -m app.cli --guards off "..."   — без слоёв защиты
"""
import argparse

from . import config
from .guards import GuardConfig
from .rag import RagBot

STATUS = {"answered": "ответ", "no_answer": "не знаю", "blocked": "заблокировано", "error": "ошибка"}


def show(result, verbose: bool) -> None:
    if result.reasoning:
        print("\nРассуждение:\n" + result.reasoning)
    print("\nОтвет: " + result.answer)
    if result.sources:
        print("\nИсточники:")
        for s in result.sources:
            print(f"  [{s['n']}] {s['title']} — {s['section']} ({s['source']}, score {s['score']})")
    if verbose and result.chunks:
        print("\nНайденные чанки:")
        for c in result.chunks:
            print(f"  [{c['n']}] {c['chunk_id']}  score={c['score']}")
    if result.guard_events:
        print("\nЗащита: " + "; ".join(result.guard_events))
    print(
        f"\n— статус: {STATUS.get(result.status, result.status)}, {result.latency_ms} мс, "
        f"токены {result.tokens_in}/{result.tokens_out}, ${result.cost_usd}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="RAG-бот по базе знаний")
    parser.add_argument("question", nargs="*", help="вопрос; без него — интерактивный режим")
    parser.add_argument("--guards", default=config.GUARDS, help="профиль защиты: on, off, prompt_only, ...")
    parser.add_argument("-v", "--verbose", action="store_true", help="показать найденные чанки")
    args = parser.parse_args()

    bot = RagBot(GuardConfig.profile(args.guards), profile_name=args.guards)
    if args.question:
        show(bot.ask(" ".join(args.question), channel="cli"), args.verbose)
        return

    print(f"RAG-бот. Модель {config.LLM_MODEL}, защита: {args.guards}. Пустая строка — выход.")
    while True:
        try:
            question = input("\nВопрос> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not question:
            break
        show(bot.ask(question, channel="cli"), args.verbose)


if __name__ == "__main__":
    main()
