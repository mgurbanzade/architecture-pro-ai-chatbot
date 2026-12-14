"""Задание 7, шаг 1: внести в базу искусственные пробелы.

Для каждой сущности из списка:
- файл сущности переносится из knowledge_base/ в data/removed/;
- в остальных документах удаляются предложения, где сущность упоминается.
Удалённые предложения сохраняются в data/removed/_sentences.json, чтобы шаг можно было
проверить и откатить (--restore).

    python scripts/make_gaps.py "Ember Line" "Lucan" "Belvigne"
    python scripts/make_gaps.py --restore
"""
import argparse
import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KB_DIR = ROOT / "knowledge_base"
REMOVED_DIR = ROOT / "data" / "removed"
LOG = REMOVED_DIR / "_sentences.json"
SENTENCE_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"“(])")


def mentions(entity: str, text: str) -> bool:
    return re.search(rf"(?<![\w]){re.escape(entity)}", text, re.IGNORECASE) is not None


def strip_mentions(text: str, entities: list[str]) -> tuple[str, list[str]]:
    removed, out_lines = [], []
    for line in text.splitlines():
        if line.startswith("#") or not any(mentions(e, line) for e in entities):
            out_lines.append(line)
            continue
        sentences = SENTENCE_RE.split(line)
        keep = [s for s in sentences if not any(mentions(e, s) for e in entities)]
        removed += [s for s in sentences if s not in keep]
        if keep:
            prefix = "- " if line.startswith("- ") and not keep[0].startswith("- ") else ""
            out_lines.append(prefix + " ".join(keep))
    return "\n".join(out_lines) + "\n", removed


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("entities", nargs="*")
    parser.add_argument("--restore", action="store_true")
    args = parser.parse_args()
    REMOVED_DIR.mkdir(parents=True, exist_ok=True)

    if args.restore:
        if not LOG.exists():
            raise SystemExit(f"Нечего восстанавливать: нет {LOG.relative_to(ROOT)}")
        log = json.loads(LOG.read_text(encoding="utf-8"))
        for name, original in log["originals"].items():
            (KB_DIR / name).write_text(original, encoding="utf-8")
        for name in log["moved_files"]:
            shutil.move(str(REMOVED_DIR / name), KB_DIR / name)
        # Наличие журнала означает «пробелы внесены» (см. scripts/run_poc.sh), поэтому переименовываем его
        LOG.replace(REMOVED_DIR / "_sentences.restored.json")
        print("База восстановлена. После этого обновите индекс: python scripts/update_index.py")
        return

    entities = args.entities
    log = {"entities": entities, "moved_files": [], "originals": {}, "sentences": {}}
    for path in sorted(KB_DIR.glob("*.md")):
        if path.name.lower() == "readme.md":
            continue
        text = path.read_text(encoding="utf-8")
        title = text.splitlines()[0].removeprefix("# ").strip()
        if any(e.lower() == title.lower() or e.lower() in title.lower().split() for e in entities):
            shutil.move(str(path), REMOVED_DIR / path.name)
            log["moved_files"].append(path.name)
            print(f"убран файл: {path.name}")
            continue
        new_text, removed = strip_mentions(text, entities)
        if removed:
            log["originals"][path.name] = text
            log["sentences"][path.name] = removed
            path.write_text(new_text, encoding="utf-8")
            print(f"{path.name}: удалено предложений {len(removed)}")
    LOG.write_text(json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")
    total = sum(len(v) for v in log["sentences"].values())
    print(f"\nУбрано файлов: {len(log['moved_files'])}, предложений в других файлах: {total}")


if __name__ == "__main__":
    main()
