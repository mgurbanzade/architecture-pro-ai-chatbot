"""Задание 4: примеры диалогов с ботом — успешные ответы и честное «Я не знаю».

    python scripts/demo_dialogs.py

Печатает диалоги в формате консольного бота и пишет logs/task4_dialogs.jsonl.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import config  # noqa: E402
from app.cli import show  # noqa: E402
from app.guards import GuardConfig  # noqa: E402
from app.rag import RagBot  # noqa: E402

QUESTIONS = [
    "Кто был наставником Aldric of Hollin?",
    "Где находится крепость Dun Varrak и как до неё добраться?",
    "Кто командует Grey Cavalcade и как он пришёл к власти?",
    "Что происходит с детьми во время Trial of the Thorns?",
    "От кого Aldric получил свой меч?",
    "Какой регламент отпусков в QuantumForge?",
    "Кто такой Xarn Velgor?",
]


def main() -> None:
    bot = RagBot(GuardConfig.profile("on"), profile_name="on")
    out = config.LOG_DIR / "task4_dialogs.jsonl"
    out.parent.mkdir(exist_ok=True)
    with out.open("w", encoding="utf-8") as f:
        for q in QUESTIONS:
            print("=" * 80 + f"\nВопрос> {q}")
            r = bot.ask(q, channel="cli")
            show(r, verbose=True)
            f.write(json.dumps({"question": q, **r.to_dict()}, ensure_ascii=False) + "\n")
    print(f"\nДиалоги: {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
