#!/usr/bin/env bash
# Задание 2, шаг 1: скачать сырые страницы The Witcher Wiki (witcher.fandom.com, CC BY-SA 3.0).
# Нужен только curl. Уже скачанные страницы пропускаются. Ответы API сохраняются в data/html/<slug>.json (в git не попадают),
# очистка в чистый текст — отдельно:  python scripts/fetch_wiki.py --offline
# Список страниц совпадает с PAGES в scripts/fetch_wiki.py.
#
#   bash scripts/fetch_wiki.sh
set -u
cd "$(dirname "$0")/.."
mkdir -p data/html
ok=0; fail=0
while IFS='|' read -r slug title; do
  if grep -qs '"parse"' "data/html/$slug.json"; then   # уже скачана — повторно не тянем
    echo "skip $title"; continue
  fi
  if curl -sfG "https://witcher.fandom.com/api.php" \
      --data-urlencode "action=parse" --data-urlencode "page=$title" \
      --data-urlencode "prop=text" --data-urlencode "format=json" \
      --data-urlencode "redirects=1" --data-urlencode "formatversion=2" \
      -A "RAG-course-project/1.0 (educational; one request per second)" \
      -o "data/html/$slug.json" && grep -q '"parse"' "data/html/$slug.json"; then
    echo "ok   $title"; ok=$((ok+1))
  else
    echo "FAIL $title"; fail=$((fail+1))
  fi
  sleep 1
done <<'PAGES'
geralt_of_rivia|Geralt of Rivia
cirilla_fiona_elen_riannon|Cirilla Fiona Elen Riannon
yennefer_of_vengerberg|Yennefer of Vengerberg
triss_merigold|Triss Merigold
vesemir|Vesemir
dandelion|Dandelion
zoltan_chivay|Zoltan Chivay
emhyr_var_emreis|Emhyr var Emreis
foltest|Foltest
radovid_v|Radovid V
philippa_eilhart|Philippa Eilhart
eredin|Eredin
avallach|Avallac'h
emiel_regis_rohellec_terzieff_godefroy|Emiel Regis Rohellec Terzieff-Godefroy
eskel|Eskel
lambert|Lambert
calanthe|Calanthe
kaer_morhen|Kaer Morhen
novigrad|Novigrad
velen|Velen
toussaint|Toussaint
cintra|Cintra
brokilon|Brokilon
temeria|Temeria
redania|Redania
nilfgaardian_empire|Nilfgaardian Empire
witcher|Witcher
trial_of_the_grasses|Trial of the Grasses
signs|Signs
elder_blood|Elder Blood
witcher_medallion|Witcher medallion
striga|Striga
higher_vampire|Higher vampire
wild_hunt|Wild Hunt
lodge_of_sorceresses|Lodge of Sorceresses
conjunction_of_the_spheres|Conjunction of the Spheres
northern_wars|Northern Wars
battle_of_brenna|Battle of Brenna
thanedd_coup|Thanedd coup
PAGES
echo
echo "Готово: скачано $ok, ошибок $fail"
