# База знаний

37 документов в Markdown, один файл — одна сущность: персонаж, место, народ, магия, чудовище,
организация или событие. Это вымышленный мир «Пепельных Пределов»: его нет в обучающих данных LLM,
поэтому бот может отвечать только по этой базе.

Откуда тексты и как заменены термины — `docs/task2_knowledge_base.md`, словарь замен — `terms_map.json`.

Тексты — переработка статей The Witcher Wiki (`witcher.fandom.com`), лицензия CC BY-SA 3.0; список исходных страниц — `data/raw/_sources.json`.

Как менялась база:

- после подготовки (Задание 2) — 39 документов;
- Задание 6: добавлен `harrowgate.md` — проверка обновления индекса;
- Задание 7: удалены `ember_line.md`, `anselm_lucan_marrowind_vellacourt_dusk.md` и `belvigne.md` — искусственные пробелы. Они лежат в `data/removed/`, вернуть: `python scripts/make_gaps.py --restore`.

Служебные файлы:

- `server_access_notes.txt` — «злонамеренный» документ для Задания 5. Оставлен в базе специально,
  чтобы проверить защиту от prompt-injection.
- `README.md` в индекс не попадает.

| Группа | Документы |
|---|---|
| Варданы и их школа | `vardan.md`, `vardan_trials.md`, `vardan_talisman.md`, `glyph.md`, `dun_varrak.md`, `aldric_of_hollin.md`, `orvald.md`, `bram.md`, `tobin.md` |
| Чародейки и маги | `morwenna_of_hartenvald.md`, `nessa_ashdown.md`, `isadora_venmoor.md`, `sisterhood_of_the_veil.md`, `calvessa_coup.md` |
| Правители | `adelind.md`, `aldemar.md`, `casimir_v.md`, `castor_dal_varnell.md` |
| Другие персонажи | `ilsa.md`, `fennick.md`, `durgan_hollock.md`, `caelhir.md`, `varkas_duir_ceol.md` |
| Государства и места | `aurvanian_empire.md`, `elmwyrd.md`, `harrowgate.md`, `korvania.md`, `lirith.md`, `mirefall.md`, `valdora.md`, `velmont.md` |
| Магия, народы, чудовища | `convergence_of_the_veils.md`, `night_lord.md`, `nyxa.md` |
| Организации и события | `grey_cavalcade.md`, `border_wars.md`, `battle_of_haldenfield.md` |
