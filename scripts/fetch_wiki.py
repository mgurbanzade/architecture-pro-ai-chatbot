"""Задание 2, шаг 1–2: скачать страницы вики и очистить до чистого текста.

Источник — The Witcher Wiki (witcher.fandom.com): мир «Ведьмака» — книги и игры.
Тексты Fandom распространяются по лицензии CC BY-SA 3.0, поэтому в data/raw/_sources.json
сохраняем ссылку на каждую страницу.

    python scripts/fetch_wiki.py                  # скачать всё из PAGES
    python scripts/fetch_wiki.py --max-words 1200
    python scripts/fetch_wiki.py --only "Geralt of Rivia"
    python scripts/fetch_wiki.py --offline        # пересобрать .md из кеша HTML без сети
    bash scripts/fetch_wiki.sh                    # то же скачивание одним curl, без Python-пакетов

Сырой HTML кешируется в data/html/ (в git не попадает): очистку можно
перенастраивать и перезапускать без повторного скачивания.
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
HTML_DIR = ROOT / "data" / "html"
WIKI = "https://witcher.fandom.com"
API = f"{WIKI}/api.php"
PAGE_URL = WIKI + "/wiki/{}"
HEADERS = {"User-Agent": "RAG-course-project/1.0 (educational; one request per second)"}

# 39 сущностей: персонажи, места, магия и мутации, чудовища, организации, события.
# Названия страниц уточняются при скачивании: API идёт по редиректам.
# Leshen, Vizima, Dimeritium, Oxenfurt убраны: почти весь их текст — про игры, после очистки < 110 слов.
# Skellige Isles не нашлась под этим названием — без неё базы хватает (39 > 30).
PAGES = [
    # персонажи
    "Geralt of Rivia", "Cirilla Fiona Elen Riannon", "Yennefer of Vengerberg", "Triss Merigold",
    "Vesemir", "Dandelion", "Zoltan Chivay", "Emhyr var Emreis", "Foltest", "Radovid V",
    "Philippa Eilhart", "Eredin", "Avallac'h", "Emiel Regis Rohellec Terzieff-Godefroy",
    "Eskel", "Lambert", "Calanthe",
    # места
    "Kaer Morhen", "Novigrad", "Velen", "Toussaint", "Cintra", "Brokilon",
    "Temeria", "Redania", "Nilfgaardian Empire",
    # мутации, магия, снаряжение
    "Witcher", "Trial of the Grasses", "Signs", "Elder Blood", "Witcher medallion",
    # чудовища и народы
    "Striga", "Higher vampire",
    # организации и события
    "Wild Hunt", "Lodge of Sorceresses", "Conjunction of the Spheres",
    "Northern Wars", "Battle of Brenna", "Thanedd coup",
]

# Разделы, после которых в статье идёт только справочный аппарат — дальше не читаем
STOP_SECTIONS = {
    "trivia", "gallery", "notes", "footnotes", "references", "sources", "see also",
    "external links", "videos", "journal entry", "journal entries", "associated quests",
    "quests", "gwent card", "gwent cards", "images", "behind the scenes", "appearances",
    "in the netflix series", "in the tv series", "in the series", "adaptations", "card",
    "maps",
}
# Разделы про игры, адаптации и автора: пропускаем раздел целиком и идём к следующему
SKIP_SECTION_RE = re.compile(
    r"^(the witcher\b|gwent|thronebreaker|blood and wine|hearts of stone|the price of neutrality"
    r"|monsterbook|wiedźmin|the world of the witcher|andrzej sapkowski|in other languages"
    r"|name$|(national |provincial )?emblems$|family tree|genealogy|dramatis personae)",
    re.IGNORECASE,
)
# Предложения, которые ссылаются на реальный мир (игры, книги, сериал, авторов, вики) — выбрасываем.
# Регистр важен: «the witcher Geralt» — персонаж мира, «The Witcher» — название игры.
META_RE = re.compile(
    r"The Witcher\b|\bWitcher [23]\b|\bChapter [IVX\d]+\b|\b(?:Prologue|Epilogue)\b|\bGwent\b"
    r"|\bThronebreaker\b|\bBlood and Wine\b|\bHearts of Stone\b|\bMonster Slayer\b|\bBattle Arena\b"
    r"|Category:|\bFor the full list\b|\bAdventure Game\b|\bMOBA\b|\bDLC\b|\bNetflix\b|\bSapkowski\b|\bPolish\b|\bSMiki55\b|\bRuttou\b"
    r"|(?i:\bCD Projekt|\b(?:in|from|of|throughout|during|opens|for) the (?:computer |video )?game\b"
    r"|\b(?:computer|video|previous|first|second|third|this|board) game\b|\bgameplay\b|\bin-game\b"
    r"|\bthe player\b|\bplayer's\b|\bplayable\b|\bside quests?\b|\binstallment\b|\bfranchise\b"
    r"|\b(?:in|from|of) the (?:books?|novels?|saga|short stor(?:y|ies)|tv series|series|show)\b"
    r"|\bnovels?\b|\btv series\b|\bseason \d|\bepisode \d|\b(?:voiced|portrayed|played) by\b|\bactress\b"
    r"|\btranslat(?:ion|or)s?\b|\bfandom\b|\bwiki\b|\binfobox\b|\billustration\b|\bconceived by\b"
    r"|\bdevelopers?\b|\bcollector'?s edition\b|\badaptation\b|\bfilm\b|\bcomics?\b)"
)
SENT_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"“(])")

# Мусор внутри статьи: инфобоксы, сноски, навигация, подписи к картинкам
DROP_SELECTORS = [
    "aside", "table", "sup", ".reference", ".references", ".navbox", ".toc", "#toc",
    ".mw-editsection", ".hatnote", ".dablink", ".notice", ".quote", ".caption", "figure",
    ".thumb", ".gallery", ".wds-tabs", "script", "style", ".noprint", ".mw-empty-elt",
    ".portable-infobox", ".spoiler", ".messagebox", ".interactive-maps-container",
]


def slugify(title: str) -> str:
    slug = re.sub(r"[^\w\s-]", "", title.lower(), flags=re.UNICODE)
    return re.sub(r"[\s-]+", "_", slug).strip("_")


def cache_path(title: str) -> Path:
    return HTML_DIR / (slugify(title) + ".json")


def fetch_html(title: str, offline: bool = False) -> tuple[str, str]:
    """Вернуть (настоящий заголовок, HTML). Онлайн — скачать и закешировать, офлайн — из кеша."""
    cached = cache_path(title)
    if offline:
        if not cached.exists():
            raise RuntimeError(f"нет кеша {cached.relative_to(ROOT)}")
        data = json.loads(cached.read_text(encoding="utf-8"))
        if "parse" in data:  # сырой ответ API, сохранённый scripts/fetch_wiki.sh
            return data["parse"]["title"], data["parse"]["text"]
        if "error" in data:
            raise RuntimeError(data["error"].get("info", "unknown error"))
        return data["title"], data["html"]
    params = {"action": "parse", "page": title, "prop": "text", "format": "json",
              "redirects": 1, "formatversion": 2}
    resp = requests.get(API, params=params, headers=HEADERS, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    if "error" in data:
        raise RuntimeError(data["error"].get("info", "unknown error"))
    real_title, html = data["parse"]["title"], data["parse"]["text"]
    HTML_DIR.mkdir(parents=True, exist_ok=True)
    cached.write_text(json.dumps({"requested": title, "title": real_title, "html": html},
                                 ensure_ascii=False), encoding="utf-8")
    return real_title, html


def clean_text(text: str) -> str:
    """Склеить пробелы, которые get_text ставит вокруг ссылок, и выкинуть мета-предложения."""
    text = re.sub(r"\s+([,.;:!?)\]])", r"\1", text)
    text = re.sub(r"([(\[])\s+", r"\1", text)
    text = re.sub(r"\s+(['’]s\b)", r"\1", text)
    text = re.sub(r"(\w)\s+-(?=\w)", r"\1-", text)  # «cat -like» → «cat-like»
    text = re.sub(r"\s*\((?:Polish|Elder Speech|Elder speech|lit\.)[^)]*\)", "", text)
    text = re.sub(r"[ \t]+", " ", text).strip()
    sentences = [x for x in SENT_SPLIT_RE.split(text) if not META_RE.search(x)]
    return " ".join(sentences).strip()


def html_to_markdown(html: str, title: str, max_words: int) -> str:
    soup = BeautifulSoup(html, "html.parser")
    root = soup.select_one(".mw-parser-output") or soup
    for sel in DROP_SELECTORS:
        for el in root.select(sel):
            el.decompose()

    lines = [f"# {title}", ""]
    words = 0
    skipping = False  # внутри раздела про игры/адаптации
    for el in root.find_all(["h2", "h3", "p", "ul", "ol"], recursive=False):
        if el.name in ("h2", "h3"):
            heading = el.get_text(" ", strip=True)
            if heading.lower() in STOP_SECTIONS or words >= max_words:
                break
            if el.name == "h2":
                skipping = bool(SKIP_SECTION_RE.search(heading))
            if skipping or SKIP_SECTION_RE.search(heading) or META_RE.search(heading):
                continue
            lines += [("## " if el.name == "h2" else "### ") + heading, ""]
            continue
        if skipping:
            continue
        if el.name in ("ul", "ol"):
            items = [clean_text(li.get_text("").strip()) for li in el.find_all("li", recursive=False)]
            items = [i for i in items if len(i.split()) >= 3]
            if not items:
                continue
            text = "\n".join(f"- {i}" for i in items)
        else:
            text = clean_text(el.get_text(""))
        if len(text.split()) < 5:
            continue
        lines += [text, ""]
        words += len(text.split())
        if words >= max_words:
            break

    # Убираем заголовки, под которыми не осталось текста
    out: list[str] = []
    for line in lines:
        if line.startswith("#"):
            while len(out) >= 2 and out[-1] == "" and out[-2].startswith("##") and \
                    line.count("#") <= out[-2].split(" ")[0].count("#"):
                out = out[:-2]
        out.append(line)
    while out and (out[-1] == "" or out[-1].startswith("##")):
        out.pop()
    return "\n".join(out) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-words", type=int, default=1200, help="сколько слов брать из статьи")
    parser.add_argument("--only", nargs="*", help="скачать только эти страницы")
    parser.add_argument("--offline", action="store_true", help="не ходить в сеть, брать HTML из data/html/")
    args = parser.parse_args()

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    sources_path = RAW_DIR / "_sources.json"
    # Полный прогон пересобирает список источников с нуля, --only дописывает в существующий
    sources = {}
    if args.only and sources_path.exists():
        sources = json.loads(sources_path.read_text(encoding="utf-8"))
    failed = []
    for title in args.only or PAGES:
        try:
            real_title, html = fetch_html(title, offline=args.offline)
            md = html_to_markdown(html, real_title, args.max_words)
            name = slugify(real_title) + ".md"
            (RAW_DIR / name).write_text(md, encoding="utf-8")
            sources[name] = {
                "title": real_title,
                "url": PAGE_URL.format(real_title.replace(" ", "_")),
                "license": "CC BY-SA 3.0",
                "words": len(md.split()),
            }
            print(f"ok   {real_title:45} {len(md.split()):5} слов → {name}")
        except Exception as exc:
            failed.append(title)
            print(f"FAIL {title}: {exc}", file=sys.stderr)
        if not args.offline:
            time.sleep(1)
    sources_path.write_text(json.dumps(sources, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nГотово: {len(sources)} документов, ошибок: {len(failed)} {failed or ''}")


if __name__ == "__main__":
    main()
