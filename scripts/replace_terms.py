"""Задание 2, шаг 3–4: заменить термины вселенной на вымышленные и сохранить базу.

    python scripts/replace_terms.py --suggest       # какие имена собственные ещё не в словаре
    python scripts/replace_terms.py --auto-add      # придумать имена для них и дописать в terms_map.json
    python scripts/replace_terms.py                 # применить словарь: data/raw → knowledge_base
    python scripts/replace_terms.py --check         # найти в базе следы исходной вселенной

Правила замены:
- ключ с заглавными буквами (имя, планета) меняется с учётом регистра: «Force» меняем,
  а глагол «force» — нет;
- ключ строчными буквами (lightsaber, droid) меняется без учёта регистра,
  регистр первой буквы сохраняется;
- длинные ключи применяются раньше коротких: «Death Star» раньше «Star…»;
- окончание множественного числа -s сохраняется: droids → mechanoids.
"""
import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
KB_DIR = ROOT / "knowledge_base"
MAP_PATH = ROOT / "terms_map.json"

# Слова-маркеры исходной вселенной и реального мира: их не должно остаться в базе
TELLTALE = [
    "Witcher", "witcher", "Geralt", "Ciri", "Cirilla", "Yennefer", "Triss", "Vesemir", "Kaer Morhen",
    "Novigrad", "Nilfgaard", "Wild Hunt", "Skellige", "Sapkowski", "CD Projekt", "Netflix",
    "Gwent", "Roach", "Rivia", "Cintra", "Temeria", "Redania", "Aen Elle", "Elder Blood",
    "Dandelion", "Jaskier", "Emhyr", "Toussaint", "Brokilon", "Velen", "Kaedwen", "Aedirn",
    "Conjunction of the Spheres", "Law of Surprise", "Trial of the Grasses", "Gwynbleidd",
    "Zireael", "Aard", "Igni", "Quen", "Yrden", "Axii", "Scoia'tael", "Wolf School",
    "School of the Wolf", "striga", "leshen", "dimeritium",
    "video game", "novel", "short story", "player", "Witcher 3", "Netflix",
    "hexer", "vedymin", "witchman", "aep", "Alder Folk", "sihil",
]

TELLTALE_ROOTS = ["witcher", "geralt", "yennefer", "nilfgaard", "temeria", "redania", "cintra",
                  "skellig", "morhen", "novigrad", "vesemir", "dandelion", "jaskier", "sapkowski",
                  "gwent", "netflix", "projekt", "toussaint", "brokilon", "kaedwen"]

# Заглавные слова, которые не являются именами вселенной: их не предлагаем к замене
COMMON_CAPS = {
    "The", "A", "An", "In", "On", "At", "As", "After", "Before", "During", "When", "While", "With",
    "His", "Her", "Their", "Its", "This", "That", "These", "Those", "However", "Although", "Despite",
    "Battle", "Grand", "General", "Master", "Knight", "Captain", "Admiral", "Commander",
    "Princess", "Queen", "King", "Lord", "Lady", "Council", "Temple", "Order", "Army", "Navy",
    "Emperor", "Empire", "Imperial", "High", "Chancellor", "Northern", "Southern", "Wars", "War",
    "City", "Palace", "Mount", "Lake", "River", "Sea", "Great", "Old", "New", "First", "Second",
    "Third", "Siege", "Era", "Age", "Day", "Kingdoms", "Brotherhood", "Sorcerers", "Sorceresses",
    "Usurper", "Regency", "Riders", "Wizards", "Dynasty", "Grandmaster", "Medallion", "Barrows",
    "Imperator", "Baroness", "Duchess", "Duchy", "Marshal", "Empress", "Mage", "Mages", "Witches",
    "Vampires", "Vampire", "Troll", "Pegasus", "Owl", "Lioness", "Stump", "Abyss", "Gorgon",
    "Flaming", "Crone", "Crones", "Windbag", "Alder", "Pond", "Ribbon", "Imperials", "Dynasties",
    "Trials", "Trial", "School", "Schools", "Elder", "Hill", "Isle", "Isles", "Bridge", "Coup",
    "Chapter", "Conclave", "Prince", "Duke", "Count", "Baron", "Sir", "Viscount", "Countess",
    "Sorceress", "Sorcerer", "Higher", "Witchers", "Mutations", "Wellspring", "Multiverse-shaping",
    "Ballad", "Cub", "Realms", "Elusive", "Prophecy", "Sovereign", "Spiral", "Frost", "Grandmama",
    "Great-grandmama", "Guild", "Whispering", "Marchioness", "Wraith", "Wraiths", "Pogrom", "Ogre",
    "Edict", "Citadel", "Cloaks", "Hierarch", "Syndicate", "Hunts", "Archpriest", "Martyr", "Raids",
    "Crescent", "Whoreson", "Yule", "Prophet", "Ducal", "Foothils", "Marsh", "Valor", "Cunning",
    "Fiery", "Vat", "Fourteenth", "Fearless", "Swan", "Hollow", "Fiend", "Sterility", "Exceptionally",
    "Accelerated", "Swamp", "Field-Marshal", "Stern", "Jackdaws", "Gull",
}


def load_map() -> dict[str, str]:
    return json.loads(MAP_PATH.read_text(encoding="utf-8")) if MAP_PATH.exists() else {}


def save_map(terms: dict[str, str]) -> None:
    MAP_PATH.write_text(json.dumps(terms, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _match_case(src: str, dst: str) -> str:
    if src.isupper() and len(src) > 1:
        return dst.upper()
    if src[0].isupper():
        return dst[0].upper() + dst[1:]
    return dst


def build_replacer(terms: dict[str, str]):
    keys = sorted(terms, key=len, reverse=True)
    sensitive = [k for k in keys if any(c.isupper() for c in k) or not k[0].isalpha()]
    insensitive = [k for k in keys if k not in set(sensitive)]

    def pattern(group: list[str], flags=0):
        if not group:
            return None
        alt = "|".join(re.escape(k) for k in group)
        # (?<![\w]) и (?![\w]) — границы слова; -s сохраняем как окончание.
        # Апостроф слева не мешает замене: 'Witcher urgently needed', Caer a'Muirehen
        return re.compile(rf"(?<![\w])({alt})(s)?(?![\w])", flags)

    rx_sensitive = pattern(sensitive)
    rx_insensitive = pattern(insensitive, re.IGNORECASE)
    lower_map = {k.lower(): v for k, v in terms.items() if k in set(insensitive)}

    def replace(text: str) -> str:
        if rx_sensitive:
            text = rx_sensitive.sub(lambda m: terms[m.group(1)] + (m.group(2) or ""), text)
        if rx_insensitive:
            text = rx_insensitive.sub(
                lambda m: _match_case(m.group(1), lower_map[m.group(1).lower()]) + (m.group(2) or ""),
                text,
            )
        return text

    return replace


def slugify(title: str) -> str:
    slug = re.sub(r"[^\w\s-]", "", title.lower())
    return re.sub(r"[\s-]+", "_", slug).strip("_")


# ---------- генератор вымышленных имён ----------
ONSETS = ["b", "br", "d", "dr", "f", "g", "gr", "h", "k", "kr", "l", "m", "n", "p", "r", "s",
          "sk", "st", "t", "th", "tr", "v", "z", "sh"]
VOWELS = ["a", "e", "i", "o", "u", "a", "e", "i", "o", "ae", "ai", "ei"]
CODAS = ["", "", "", "n", "r", "l", "s", "th", "k", "m", "d", "x"]


def invent_name(original: str, taken: set[str]) -> str:
    seed = int(hashlib.sha1(original.encode()).hexdigest(), 16)
    for attempt in range(50):
        s = seed + attempt * 7919
        syllables = 2 + (s % 2 if len(original) > 5 else 0)
        name = ""
        for i in range(syllables):
            s, a = divmod(s, len(ONSETS))
            s, b = divmod(s, len(VOWELS))
            s, c = divmod(s, len(CODAS))
            name += ONSETS[a] + VOWELS[b] + (CODAS[c] if i == syllables - 1 else "")
        name = name.capitalize()
        if name not in taken and name.lower() != original.lower() and len(name) >= 4:
            return name
    raise RuntimeError(f"Не удалось придумать имя для {original}")


# ---------- поиск имён собственных, которых нет в словаре ----------
def proper_noun_candidates(texts: list[str], terms: dict[str, str]) -> Counter:
    from wordfreq import zipf_frequency

    known = set()
    for k in terms:
        known.update(re.findall(r"[\w'’-]+", k))
    counter: Counter = Counter()
    for text in texts:
        for line in text.splitlines():
            if line.startswith("#"):
                continue
            # Не берём первое слово предложения: там заглавная буква по правилам языка
            for m in re.finditer(r"(?<![.!?:]\s)(?<!^)\b([A-Z][\w'’]*(?:-[\w'’]+)*)", line):
                word = m.group(1).rstrip("'’").removesuffix("'s").removesuffix("’s")
                if len(word) < 3 or word in known or word in COMMON_CAPS:
                    continue
                # Множественное число известного термина (Temerians) уже заменится по правилу -s
                if word.endswith("s") and word[:-1] in known:
                    continue
                # Составное слово из известных частей (Nilfgaard-Nordling, Nilfgaard-occupied)
                parts = word.split("-")
                if len(parts) > 1 and all(x in known or x.lower() == x or x in COMMON_CAPS for x in parts):
                    continue
                if zipf_frequency(word.lower(), "en") >= 4.0:
                    continue
                counter[word] += 1
    return counter


def raw_texts() -> dict[str, str]:
    return {p.name: p.read_text(encoding="utf-8") for p in sorted(RAW_DIR.glob("*.md"))}


def check(kb_texts: dict[str, str], terms: dict[str, str]) -> int:
    hits = 0
    for name, text in kb_texts.items():
        found = []
        for word in sorted(set(TELLTALE) | set(terms)):
            flags = 0 if any(c.isupper() for c in word) else re.IGNORECASE
            n = len(re.findall(rf"(?<![\w]){re.escape(word)}(?![\w])", text, flags))
            # Вымышленное имя может совпасть с ключом (например, «Order»): пропускаем
            if n and word not in terms.values():
                found.append(f"{word}×{n}")
        # Корни ищем и внутри слов: witcheress, Nilfgaard-occupied
        for root in TELLTALE_ROOTS:
            n = len(re.findall(re.escape(root), text, re.IGNORECASE))
            if n:
                found.append(f"*{root}*×{n}")
        if found:
            hits += 1
            print(f"{name}: {', '.join(found)}")
    print(f"Файлов со следами исходной вселенной: {hits}")
    return hits


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--suggest", action="store_true")
    parser.add_argument("--auto-add", action="store_true")
    parser.add_argument("--min-count", type=int, default=1)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    terms = load_map()
    texts = raw_texts()

    if args.suggest or args.auto_add:
        cands = proper_noun_candidates(list(texts.values()), terms)
        cands = Counter({w: n for w, n in cands.items() if n >= args.min_count})
        for word, n in cands.most_common():
            print(f"{n:4}  {word}")
        print(f"\nКандидатов: {len(cands)}")
        if args.auto_add:
            taken = set(terms.values())
            for word, _ in cands.most_common():
                new = invent_name(word, taken)
                terms[word] = new
                taken.add(new)
            save_map(terms)
            print(f"Добавлено в {MAP_PATH.name}: {len(cands)}. Всего терминов: {len(terms)}")
        return

    replace = build_replacer(terms)
    if args.check:
        kb = {p.name: p.read_text(encoding="utf-8") for p in sorted(KB_DIR.glob("*.md"))
              if p.name.lower() != "readme.md"}
        check(kb, terms)
        return

    KB_DIR.mkdir(exist_ok=True)
    mapping = {}
    for name, text in texts.items():
        new_text = replace(text)
        title = new_text.splitlines()[0].removeprefix("# ").strip()
        new_name = slugify(title) + ".md"
        (KB_DIR / new_name).write_text(new_text, encoding="utf-8")
        mapping[name] = new_name
        print(f"{name:45} → {new_name}")
    (ROOT / "data" / "file_map.json").write_text(
        json.dumps(mapping, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"\nСохранено документов: {len(mapping)} в {KB_DIR.relative_to(ROOT)}/")


if __name__ == "__main__":
    main()
