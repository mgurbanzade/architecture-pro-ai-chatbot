# Задание 2. Подготовка базы знаний

## 1. Вселенная и источник

- **Исходный мир** — «Ведьмак» (The Witcher Wiki, `witcher.fandom.com`). Тексты Fandom распространяются по лицензии CC BY-SA 3.0, ссылка на каждую страницу сохранена в `data/raw/_sources.json`.
- **Почему он.** Мир большой и связный: персонажи, государства, магия, чудовища, войны. Получаются вопросы с ответами в одном или нескольких документах. Модели хорошо знают этот мир, поэтому замена терминов действительно проверяет, что бот отвечает по базе, а не по памяти.
- **Итог.** 39 документов, ~35 тыс. слов, один файл — одна сущность (`knowledge_base/`, перечень — `knowledge_base/README.md`). В итоговом репозитории их 37: в Задании 6 добавлен 1 документ, в Задании 7 удалены 3.

| Группа | Сколько | Примеры (новые названия) |
|---|---|---|
| Персонажи | 17 | Aldric of Hollin, Ilsa, Morwenna of Hartenvald, Orvald |
| Государства и места | 9 | Aurvanian Empire, Velmont, Elmwyrd, Dun Varrak |
| Магия, мутации, снаряжение | 5 | Vardan Trials, Glyph, Ember Line, Vardan talisman |
| Народы и чудовища | 2 | Night lord, Nyxa |
| Организации и события | 6 | Grey Cavalcade, Sisterhood of the Veil, Border Wars, Calvessa coup |

## 2. Скачивание и очистка

| Шаг | Скрипт | Что делает |
|---|---|---|
| 1 | `scripts/fetch_wiki.sh` | `curl` к API вики (`action=parse`), 1 запрос в секунду; сырой HTML сохраняется в `data/html/` (в git не попадает) |
| 2 | `scripts/fetch_wiki.py --offline` | HTML → Markdown: заголовок, разделы `##`/`###`, абзацы и списки |

Что вырезается при очистке:

- **Разметка вики**: инфобоксы, таблицы, сноски, навигация, подписи к картинкам, галереи.
- **Справочные разделы** (`STOP_SECTIONS`): Trivia, Notes, References, Gallery, Videos и т. п. — после них статья больше не читается.
- **Разделы про игры, адаптации и автора** (`SKIP_SECTION_RE`): «The Witcher 2/3», Gwent, Blood and Wine, «Andrzej Sapkowski», гербы из инфобокса. Такой раздел пропускается целиком, дальше чтение продолжается.
- **Отдельные предложения о реальном мире** (`META_RE`): «in the game», «the player», «Chapter IV», «voiced by», «graphic novel», «Netflix» и т. п.

Регистр в фильтре важен: «the witcher Geralt» — персонаж мира, «The Witcher» — название игры.

Четыре страницы (Leshen, Vizima, Dimeritium, Oxenfurt) после очистки дали меньше 110 слов и убраны из базы. Страница Oxenfurt позже пригодилась как «новый документ» для Задания 6.

## 3. Замена терминов

Скрипт — `scripts/replace_terms.py`, словарь — `terms_map.json` (588 пар «исходное → вымышленное»).

**Как собран словарь**

1. **Кураторская часть (~270 пар)** — ключевые сущности, названия подобраны вручную в одном стиле:
   - персонажи;
   - государства и прилагательные от них (`Temeria → Valdora`, `Temerian → Valdoran`);
   - знаки, мутации, школы ведьмаков;
   - расы (`elves → sidhari`, `dwarves → kharuns`), чудовища, деньги (`orens → dravs`), организации, события, праздники.
2. **Автоматическая часть (~320 пар)** — второстепенные имена:
   - `--suggest` ищет слова с заглавной буквы, которых нет в словаре и которые редки в английском (`wordfreq`, zipf < 4);
   - `--auto-add` придумывает для них имена генератором слогов. Генератор детерминированный: одно и то же исходное имя всегда даёт одно и то же новое.
3. Сгенерированные имена, совпавшие с обычными английскими словами, заменены вручную (`Gwenllech → Like` → `Tenvallen`).

**Правила замены**

- Ключ с заглавной буквой меняется с учётом регистра: `Sign → Glyph` не трогает «a sign of».
- Ключ строчными меняется без учёта регистра, регистр первой буквы сохраняется: `witcher → vardan`, `Witchers → Vardans`.
- Длинные ключи применяются раньше коротких: `Wild Hunt` раньше `Hunt`, `Kaer Morhen` раньше `Kaer`.
- Окончание `-s` сохраняется: `Nilfgaardians → Aurvanians`.
- Фразы-маркеры заменены целиком, например перечень переводов слова «ведьмак» («also known as a wiccan, hexer, vedymin…») → «also known as a monster warden».
- Файлы переименованы по новым заголовкам; соответствие старых и новых имён — `data/file_map.json`.

**Примеры**

| Исходное | Вымышленное | Что это |
|---|---|---|
| Geralt of Rivia | Aldric of Hollin | главный герой |
| Ciri / Cirilla | Ilsa / Ilsabet | приёмная дочь героя |
| Yennefer of Vengerberg | Morwenna of Hartenvald | чародейка |
| witcher | vardan | профессия охотника на чудовищ |
| Kaer Morhen | Dun Varrak | крепость школы |
| School of the Wolf | School of the Raven | школа ведьмаков |
| Trial of the Grasses | Trial of the Thorns | мутация |
| Signs (Aard, Igni) | Glyphs (Vorn, Pyrr) | простая магия |
| Elder Blood | Ember Line | наследственный дар |
| Wild Hunt | Grey Cavalcade | армия из другого мира |
| Aen Elle | Tel Vael | народ |
| Nilfgaard | Aurvane | империя |
| Conjunction of the Spheres | Convergence of the Veils | катастрофа прошлого |
| Lodge of Sorceresses | Sisterhood of the Veil | тайное общество |
| striga / higher vampire | nyxa / night lord | чудовища |
| the Continent | the Heartland | материк |
| unicorns, hedgehog | starhorns, porcupine | узнаваемые сюжетные детали (добавлены после проверки LLM) |

Фрагмент до и после:

> **До:** Geralt of Rivia was a legendary witcher of the School of the Wolf active throughout the 13th century. He loved the sorceress Yennefer, … and became Ciri's adoptive father.
>
> **После:** Aldric of Hollin was a legendary vardan of the School of the Raven active throughout the 13th century. He loved the sorceress Morwenna, … and became Ilsa's adoptive father.

## 4. Проверка

1. **Следы исходного мира**: `python scripts/replace_terms.py --check`. Скрипт ищет:
   - все ключи словаря;
   - маркеры вроде «Geralt», «Witcher 3», «Gwent», «Netflix», «Sapkowski»;
   - корни внутри слов (`witcheress`, `Nilfgaard-occupied`).

   Результат: **0 файлов со следами**.
2. **Читаемость** проверена вручную на 10 документах: тексты связные, имена согласованы между документами (Aldric в `aldric_of_hollin.md` и в `orvald.md` — один и тот же персонаж).
3. **Узнаёт ли мир LLM**: `scripts/check_recognition.py`, модель `gpt-6-luna` без контекста. Модели показывали фрагменты 4 документов до и после замены и задавали прямые вопросы о сущностях базы. Результат — в `docs/task2_recognition.md`, вывод — ниже.

**Результат** (`docs/task2_recognition.md`, модель `gpt-6-luna`):

| Проверка | До замены | После замены |
|---|---|---|
| Фрагмент 220 слов: «из какого произведения?» | узнан 4 из 4 («Ведьмак», уверенность 0.99–1.0) | узнан 2 из 4 |
| Прямой вопрос о сущности без контекста («Кто возглавляет Grey Cavalcade?») | — | 4 из 4: «не знаю» |

**Как читать результат**

- **Имён, мест и фактов базы модель не знает.**
  - На прямые вопросы она отвечает «не знаю» и не выдумывает.
  - Значит, ответить по памяти она не может, и проверка RAG честная: правильный ответ возможен только из найденных чанков. Это подтверждают Задания 4 и 7.
- **По двум фрагментам модель всё же угадала исходный мир.** Она узнала не названия, а сюжетные мотивы:
  - ребёнок, обещанный в награду за снятое проклятие, — `ilsa.md`;
  - мутанты — охотники на чудовищ, которых готовят в школах через испытания травами, — `vardan_trials.md`.
- **Что пробовали.** После первой проверки заменили ещё несколько деталей:
  - ёж → porcupine, единороги → starhorns;
  - «кошачьи глаза» → «owl-like», «Children of Destiny» → «Children of Omen», «Gate of the Worlds» → «Veilgate».

  По фрагменту о Grey Cavalcade модель теперь уверенно отвечает «не узнаю»; в первый раз она колебалась (recognized=true при уверенности 0.12). Фрагменты `ilsa.md` и `vardan_trials.md` узнаются по-прежнему.
- **Где предел замены.** Убрать сюжетные мотивы полностью можно только переписав сюжет, то есть изменив факты базы. Мы этого не делали: сохранили «стиль и логику мира», как требует задание.
- **Для RAG важен второй тест** — модель не знает фактов базы. Он пройден.

## 5. Как воспроизвести

```bash
bash scripts/fetch_wiki.sh                 # скачать 39 страниц (нужен только curl)
python scripts/fetch_wiki.py --offline     # очистить → data/raw/
python scripts/replace_terms.py --suggest  # кандидаты в словарь
python scripts/replace_terms.py            # применить словарь → knowledge_base/
python scripts/replace_terms.py --check    # следы исходного мира: должно быть 0
python scripts/check_recognition.py        # проверка через LLM
```
