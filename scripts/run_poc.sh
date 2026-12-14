#!/usr/bin/env bash
# Прогон PoC на своей машине (Mac/Linux): шаги, которым нужен OpenAI API.
# Ключ берётся из .env (OPENAI_API_KEY) и никуда не выводится.
#
#   bash scripts/run_poc.sh 1   # индекс, примеры поиска, порог MIN_SCORE, проверка «узнаёт ли LLM мир»
#   bash scripts/run_poc.sh 2   # этап 1 заново + диалоги, тесты защиты, обновление индекса, пробелы, golden set
#   bash scripts/run_poc.sh 3   # только диалоги и golden set — после доработки поиска
#
# Всё, что выводится на экран, сохраняется в logs/poc_*.txt.
set -euo pipefail
cd "$(dirname "$0")/.."
stage="${1:-1}"

PY=""
for c in python3.11 python3.12 python3.13 python3.10 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)'; then
    PY="$c"; break
  fi
done
[ -n "$PY" ] || { echo "Нужен Python 3.10+ (например: brew install python@3.11)"; exit 1; }

if ! grep -qs '^OPENAI_API_KEY=sk-' .env; then
  echo "В .env нет OPENAI_API_KEY. Выполните: cp .env.example .env — и впишите ключ после OPENAI_API_KEY="
  exit 1
fi

if [ ! -x .venv/bin/python ]; then
  echo "Создаю .venv ($("$PY" --version))"
  "$PY" -m venv .venv
fi
.venv/bin/pip install -q --disable-pip-version-check -r requirements.txt
P=.venv/bin/python
mkdir -p logs

stage1() {
  echo "== Задание 3: индекс"
  $P scripts/build_index.py | tee logs/poc_build_index.txt
  echo "== Задание 3: примеры поиска"
  {
    $P scripts/search_index.py "Кто обучал Aldric of Hollin?" -k 3
    $P scripts/search_index.py "Как vardan talisman реагирует на магию?" -k 3
    $P scripts/search_index.py "суперпароль root swordfish" -k 3
  } | tee logs/search_examples.txt
  echo "== Задание 3–4: порог MIN_SCORE"
  $P scripts/calibrate_min_score.py | tee logs/poc_calibration.txt
  echo "== Задание 2: узнаёт ли LLM исходный мир"
  $P scripts/check_recognition.py | tee logs/poc_recognition.txt
}

stage2() {
  if [ -f data/removed/_sentences.json ]; then
    echo "Пробелы Задания 7 уже внесены. Чтобы прогнать этап 2 заново: python scripts/make_gaps.py --restore"
    exit 1
  fi
  # Новый документ Задания 6 должен прийти уже после сборки индекса
  if [ -f knowledge_base/harrowgate.md ]; then mv knowledge_base/harrowgate.md data/incoming/harrowgate.md; fi
  stage1   # база могла измениться — пересобираем индекс и повторяем проверки
  echo "== Задание 4: диалоги"
  $P scripts/demo_dialogs.py | tee logs/poc_dialogs.txt
  echo "== Задание 5: тесты защиты"
  $P scripts/run_security_tests.py | tee logs/poc_security.txt
  echo "== Задание 6: новый документ → инкрементальное обновление индекса"
  cp data/incoming/harrowgate.md knowledge_base/
  {
    $P scripts/update_index.py
    $P -m app.cli "Кто жил на месте Harrowgate до прихода людей?"
  } | tee logs/poc_update_add.txt
  echo "== Задание 7: пробелы в базе → обновление индекса → golden set"
  {
    $P scripts/make_gaps.py "Ember Line" "Lucan" "Belvigne"
    $P scripts/update_index.py
  } | tee logs/poc_gaps.txt
  $P scripts/evaluate.py | tee logs/poc_eval.txt
}

case "$stage" in
  1) stage1 ;;
  2) stage2 ;;
  3)  # повторная проверка после доработки поиска (лимит чанков на документ)
    echo "== Задание 4: диалоги"
    $P scripts/demo_dialogs.py | tee logs/poc_dialogs.txt
    echo "== Задание 7: golden set"
    $P scripts/evaluate.py | tee logs/poc_eval.txt
    ;;
  *) echo "Этап: 1, 2 или 3"; exit 1 ;;
esac
echo
echo "Готово: этап $stage. Результаты — в logs/ и docs/."
