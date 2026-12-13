# BFIT-Connect – Grundgerüst für die Machbarkeits-Prototypen (Kapitel 8)

Gemeinsame Basis für P1–P4: Docker-Compose mit PostgreSQL/PostGIS, Django (GeoDjango) und
selbst betriebenem GraphHopper, dazu das Fachklassenmodell, ein Testdaten-Generator, ein
Health-Endpunkt und ein Messskript. Die eigentliche Prototyp-Logik liegt in den leeren Apps.

## 1. Voraussetzungen

- Docker Desktop (oder Colima) mit Docker Compose v2, Apple Silicon (arm64) und x86 gehen beide
- mind. **4 GB RAM** für Docker (GraphHopper läuft mit `-Xmx2g`, belegt ca. 1,2 GB)
- ca. **3,5 GB Plattenplatz**: Images ≈ 3 GB, OSM-Auszug ≈ 160 MB, GraphHopper-Graph ≈ 120 MB

## 2. Starten

```bash
cp .env.example .env          # Passwort und DJANGO_SECRET_KEY eintragen
./scripts/osm_laden.sh        # lädt data/region.osm.pbf (Regierungsbezirk Freiburg)
docker compose up -d --build
```

## 3. Erster Start von GraphHopper

Beim ersten Start importiert GraphHopper den OSM-Auszug nach `graphhopper/cache/`
(einige Minuten, je nach Rechner auch unter einer Minute). Fortschritt:

```bash
docker compose logs -f graphhopper
```

Fertig, wenn `Started Server` erscheint. Danach wird der Graph nur noch geladen.
Nach einem neuen OSM-Auszug `graphhopper/cache/` leeren (außer `.gitkeep`).

Prüfen:

```bash
curl localhost:8000/api/health
curl "localhost:8989/route?point=47.6586,9.1772&point=47.6894,9.1866&profile=foot"
```

## 4. Admin-Zugang

```bash
docker compose exec app python manage.py createsuperuser
```

Admin: <http://localhost:8000/admin/>

## 5. Testdaten für P1

```bash
docker compose exec app python manage.py testdaten_erzeugen --restaurants 1700 --gerichte 50 --seed 42
```

Mit `--loeschen` werden vorher alle Restaurants der Quelle „Testdaten“ entfernt.
Erzeugt 1.700 Restaurants im Umkreis von 10 km um Konstanz und 85.000 Gerichte in ca. 4 s
(15 % vegan, 25 % vegetarisch, 10 % ohne Allergenangabe).

## 6. Tests

```bash
docker compose exec app pytest
```

## 7. Messen

```bash
python3 scripts/messen.py --url "http://localhost:8000/api/health" -n 200 --warmup 10 --name P1
```

Mehrere `--url` werden reihum aufgerufen, `--timeout` setzt das Timeout je Anfrage (s).
Ausgabe: Anzahl, Fehler, Median, 95. Perzentil, Maximum in ms. Rohwerte, Kommandozeile und
Rechnerinfos landen in `ergebnisse/<name>_<datum-uhrzeit>.json`. Nur Standardbibliothek,
läuft also mit jedem Python ≥ 3.9 auf dem Host.

## 8. Aufteilung

| App | Prototyp | Zugang | Bericht |
|---|---|---|---|
| `bestand` | gemeinsames Fachklassenmodell, Admin, Generator, `/api/health` | `/admin/` | – |
| `suche` | P1 Suche (SF-07) | `GET /api/suche?lat=…&lon=…&umkreis=…` | `ergebnisse/P1.md` |
| `weg` | P2 Weg (SF-08), GraphHopper über `settings.GRAPHHOPPER_URL` | `GET /api/weg?start_lat=…&start_lon=…&restaurant_id=…&art=zu_fuss` | `ergebnisse/P2.md` |
| `uebernahme` | P3 Übernahmelauf (SF-04), OSM-Auszug in `data/` (im app-Container `/data`) | Befehl `python manage.py uebernahme --datei /data/region.osm.pbf` | `ergebnisse/P3.md` |
| `betreiber` | P4 Betreiber- und Verwaltungsdialog (SF-01–03, 05, 06) | `/betreiber/` (Betreiber), `/admin/` (Verwaltung) | `ergebnisse/P4.md` |

Alle vier Prototypen sind auf `master` zusammengeführt und laufen gemeinsam (eine Datenbank, ein app-Container).
Migration `bestand/0002` entfernt `Gericht.zuletzt_bestaetigt_am` („Gericht bestätigen“ ist nicht mehr im Entwurf).

Model-Änderungen am gemeinsamen Bestand bitte abstimmen und mit
`docker compose exec app python manage.py makemigrations bestand` als eigene Migration einchecken.
Ein Test prüft, dass Models und Migrationen zusammenpassen.

## Basis-App-Simulation (Test der Schnittstellen)

<http://localhost:8000/basis-app/> simuliert die Mixed-Reality-App: Standort per Klick in die Karte oder per
Schnellwahl, Umkreis (max. 5 km) und Filter setzen, „Suchen“ ruft `GET /api/suche` auf und zeigt die Treffer
nummeriert auf der Karte und in der Liste. Ein Klick auf einen Treffer ruft `GET /api/weg` (zu Fuß / mit Fahrzeug)
auf und zeichnet den Weg (blau = GraphHopper, rot gestrichelt = Luftlinie). Unten stehen die aufgerufene URL,
HTTP-Status, Antwortzeit, die rohe JSON-Antwort und automatische Prüfungen (z. B. alle Treffer im Umkreis, sortiert,
Entfernung passt zur selbst berechneten Luftlinie, Filter eingehalten, Weg beginnt am Standort und endet am
Restaurant, Geschwindigkeit plausibel). Karte: Leaflet 1.9.4 und Kacheln werden aus dem Internet geladen; Standard
sind die Kacheln von openstreetmap.de, weil tile.openstreetmap.org ohne `Referer` (z. B. Waterfox) nur
„Access blocked“ liefert; openstreetmap.org ist oben rechts als Ebene wählbar.

## Simulierte Betreiberdaten (zum Testen der Basis-App)

OSM liefert keine Gerichte, Allergene und Öffnungszeiten. Damit Filter und „nur geöffnete“ testbar sind, simuliert
`betreiber_simulieren`, dass sich Betreiber echter OSM-Restaurants registrieren (Inhaberschaft bestätigt) und ihre
Daten pflegen: passende Küche, Preisniveau, Angebot, Öffnungszeiten und 6–18 Gerichte mit Allergenen. Die Gerichte
passen zur Art (Asia → Currys, Pho, Frühlingsrollen; Café → nur Kaffee und Kuchen; Pizzeria → Pizza/Pasta …), siehe
`app/betreiber/simulation_katalog.py`. Etwa 10 % der Anträge bleiben unbestätigt (ohne Daten).

```bash
docker compose exec app python manage.py betreiber_simulieren --anzahl 200          # um Konstanz, 8 km
docker compose exec app python manage.py betreiber_simulieren --loeschen            # nur Simulation entfernen
docker compose exec app python manage.py uebernahme --datei /data/region.osm.pbf    # danach: OSM-Küchen zurück
```

Restaurants mit echtem Betreiber (z. B. aus dem Portal) bleiben unberührt. Die simulierten Konten
(`…@betreiber.example`) haben kein nutzbares Passwort.

## Datenquelle OpenStreetMap

Kartendaten und Restaurantdaten aus OpenStreetMap: **© OpenStreetMap-Mitwirkende**, verfügbar unter der
Open Database License (ODbL 1.0), <https://www.openstreetmap.org/copyright>. Der Auszug stammt von Geofabrik
(siehe `data/README.md`). Übernahme in den Bestand (P3):

```bash
docker compose exec app python manage.py uebernahme --datei /data/region.osm.pbf --quelle OpenStreetMap
```

## 9. Abweichungen

Versionen geprüft am 12.12.2026 (Docker Hub, PyPI, GitHub Releases):

| Komponente | Gewählt | Begründung |
|---|---|---|
| PostgreSQL/PostGIS | eigenes Image `db/Dockerfile`: `postgres:18.7-trixie` + `postgresql-18-postgis-3=3.7.0+dfsg-3.pgdg13+1` | Vorgabe war das offizielle `postgis/postgis` (PG 18). Dessen Tags `18-3.7`/`18-3.6` werden **nur für amd64** gebaut, auf Apple Silicon liefe es nur emuliert. Das eigene Image nutzt dasselbe Rezept wie das postgis/postgis-Debian-Image (offizielles postgres-Image + PGDG-Paket) und läuft nativ auf arm64. PostGIS-Version im Betrieb: 3.7.0. |
| GraphHopper | 11.1, JAR aus dem GitHub-Release, SHA-256 im Dockerfile geprüft | wie vorgegeben |
| Java | `eclipse-temurin:21.0.13.1_2-jre` | LTS, arm64 verfügbar |
| Python | `python:3.14.11-slim-trixie`, GDAL/GEOS/PROJ aus Debian trixie | wie vorgegeben |
| Django | 5.2.20 (LTS, offiziell für Python 3.14 freigegeben) | wie vorgegeben |
| psycopg | 3.3.10 (`psycopg[binary]`) | wie vorgegeben |
| pytest / pytest-django | 9.2.0 / 4.14.0 | wie vorgegeben |

Weitere Hinweise:

- PostGIS wird beim ersten DB-Start per `db/initdb-postgis.sh` in der Anwendungs-DB und in
  `template1` angelegt, damit auch die Test-DB von pytest-django PostGIS hat.
- GraphHopper 11 verlangt alle von den Custom Models genutzten Encoded Values explizit in
  `graph.encoded_values`; die Liste in `graphhopper/config.yml` ist auf `foot` + `car` abgestimmt.
  Beide Profile nutzen Contraction Hierarchies (schnelle Antworten für P2).
- Der Compose-Healthcheck von GraphHopper hat eine `start_period` von 15 min für den Erstimport.
