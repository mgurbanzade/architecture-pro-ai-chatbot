"""Задание 3: пример запроса к индексу — только поиск, без LLM.

    python scripts/search_index.py "Кто обучал Aldric of Hollin?" -k 3
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.vectorstore import load_store  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("query", nargs="+")
    parser.add_argument("-k", type=int, default=3)
    args = parser.parse_args()

    query = " ".join(args.query)
    store = load_store()
    print(f"Запрос: {query}\n")
    for rank, (doc, score) in enumerate(store.similarity_search_with_score(query, k=args.k), 1):
        m = doc.metadata
        text = doc.page_content.split("\n\n", 1)[-1]
        print(f"#{rank}  score={score:.3f}  {m['chunk_id']}  ({m['title']} — {m['section']})")
        print("    " + text[:400].replace("\n", " ") + ("…" if len(text) > 400 else ""))
        print()


if __name__ == "__main__":
    main()
