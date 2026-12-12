#!/usr/bin/env bash
# P3-Messläufe; alle Befehle und Ausgaben landen in ergebnisse/P3_protokoll.txt.
# Voraussetzung: docker compose up, data/region.osm.pbf und data/konstanz_dublette.osm.pbf (scripts/p3_dublette.py).
set -u
cd "$(dirname "$0")/.."
P=ergebnisse/P3_protokoll.txt
: > "$P"

abschnitt() { printf '\n==================== %s ====================\n' "$*" | tee -a "$P"; }
befehl() {
  printf '\n$ %s\n' "$*" >> "$P"
  bash -c "$*" >> "$P" 2>&1
  printf '[Exit-Code %s]\n' "$?" >> "$P"
}
sql() { befehl "docker compose exec -T db sh -c 'psql -U \$POSTGRES_USER -d \$POSTGRES_DB -c \"$1\"'"; }
zaehlen() { sql "SELECT (SELECT count(*) FROM bestand_restaurant) AS restaurants, (SELECT count(*) FROM bestand_datenbezug) AS datenbezuege, (SELECT count(*) FROM bestand_speisekarte) AS speisekarten, (SELECT count(*) FROM bestand_restaurant WHERE moegliche_dublette_von_id IS NOT NULL) AS markierte_dubletten, (SELECT max(abgerufen_am) FROM bestand_datenbezug) AS letzter_abruf"; }
dubletten() { sql "SELECT b.id, b.name, d.externe_kennung AS kennung, a.id AS dublette_von, a.name AS name_von, da.externe_kennung AS kennung_von, round(ST_Distance(a.lage, b.lage)::numeric, 1) AS abstand_m FROM bestand_restaurant b JOIN bestand_restaurant a ON a.id = b.moegliche_dublette_von_id LEFT JOIN bestand_datenbezug d ON d.restaurant_id = b.id LEFT JOIN bestand_datenbezug da ON da.restaurant_id = a.id ORDER BY b.id"; }
# Prüfsumme über alle Restaurants und Datenbezüge (ohne einfache Anführungszeichen wegen der Shell-Quotierung)
pruefsumme() { sql "SELECT md5(string_agg(concat_ws(chr(124), r.id, r.name, r.lage, r.moegliche_dublette_von_id, d.externe_kennung, d.abgerufen_am), chr(44) ORDER BY r.id)) AS pruefsumme_bestand FROM bestand_restaurant r JOIN bestand_datenbezug d ON d.restaurant_id = r.id"; }
UE="docker compose exec -T app python manage.py uebernahme"

abschnitt "Rahmen"
befehl "date '+%Y-%m-%d %H:%M:%S %Z'"
befehl "git rev-parse --short HEAD && git branch --show-current"
befehl "ls -l data/*.pbf"

abschnitt "1. Bestand leeren (Testdaten weggelassen)"
sql "TRUNCATE bestand_restaurant CASCADE; DELETE FROM bestand_externedatenquelle;"
zaehlen

abschnitt "2. Lauf Konstanz (Standard-bbox)"
befehl "$UE --datei /data/region.osm.pbf --quelle OpenStreetMap"
zaehlen
dubletten

abschnitt "3. Gleicher Lauf erneut (Idempotenz)"
befehl "$UE --datei /data/region.osm.pbf --quelle OpenStreetMap"
zaehlen

abschnitt "4. Lauf mit zusätzlichem Doppeleintrag (data/konstanz_dublette.osm.pbf)"
befehl "$UE --datei /data/konstanz_dublette.osm.pbf --quelle OpenStreetMap"
zaehlen
dubletten
abschnitt "4b. Wieder Originaldatei: künstlicher Eintrag wird entfernt"
befehl "$UE --datei /data/region.osm.pbf --quelle OpenStreetMap"
zaehlen

abschnitt "5. Fehlerhafte Datei (auf die Hälfte abgeschnitten)"
befehl "head -c \$(( \$(stat -f%z data/region.osm.pbf 2>/dev/null || stat -c%s data/region.osm.pbf) / 2 )) data/region.osm.pbf > data/region_abgeschnitten.osm.pbf && ls -l data/region_abgeschnitten.osm.pbf"
abschnitt "5a. Bestand vorher"
zaehlen
pruefsumme
befehl "$UE --datei /data/region_abgeschnitten.osm.pbf --quelle OpenStreetMap"
abschnitt "5b. Bestand nachher"
zaehlen
pruefsumme
befehl "rm -f data/region_abgeschnitten.osm.pbf"

abschnitt "6. Ganzer Regierungsbezirk Freiburg (ohne bbox)"
befehl "$UE --datei /data/region.osm.pbf --quelle OpenStreetMap --ganzer-auszug"
zaehlen
befehl "$UE --datei /data/region.osm.pbf --quelle OpenStreetMap --ganzer-auszug"

abschnitt "7. Sichtbarkeit im Django-Admin"
befehl "docker compose exec -T app python manage.py shell -c \"
from django.contrib.auth import get_user_model
from django.test import Client
admin = get_user_model().objects.filter(is_superuser=True).first()
c = Client(); c.force_login(admin)
for url in ('/admin/bestand/restaurant/?q=Adler', '/admin/bestand/externedatenquelle/'):
    a = c.get(url); text = a.content.decode()
    print(url, 'HTTP', a.status_code, '| Adler gefunden:' if 'Adler' in url else '| Lizenzhinweis:', ('Adler' in text) if 'Adler' in url else ('OpenStreetMap-Mitwirkende' in text))
\""
echo "Protokoll: $P"
