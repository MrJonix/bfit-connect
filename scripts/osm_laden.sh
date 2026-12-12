#!/usr/bin/env bash
# Lädt den Geofabrik-Auszug „Regierungsbezirk Freiburg“ nach data/region.osm.pbf.
set -euo pipefail
URL="https://download.geofabrik.de/europe/germany/baden-wuerttemberg/freiburg-regbez-latest.osm.pbf"
ZIEL="$(cd "$(dirname "$0")/.." && pwd)/data/region.osm.pbf"

if [[ -f "$ZIEL" && "${1:-}" != "--neu" ]]; then
  echo "Bereits vorhanden: $ZIEL (mit --neu erneut laden)"
  exit 0
fi

echo "Lade $URL ..."
curl -fL --retry 3 -o "$ZIEL.part" "$URL"
curl -fsSL "$URL.md5" | awk '{print $1}' > "$ZIEL.md5"
if command -v md5sum >/dev/null; then IST=$(md5sum "$ZIEL.part" | awk '{print $1}'); else IST=$(md5 -q "$ZIEL.part"); fi
if [[ "$IST" != "$(cat "$ZIEL.md5")" ]]; then
  echo "MD5-Prüfsumme stimmt nicht – Download verworfen." >&2
  rm -f "$ZIEL.part" "$ZIEL.md5"; exit 1
fi
mv "$ZIEL.part" "$ZIEL"; rm -f "$ZIEL.md5"
echo "Fertig: $ZIEL ($(du -h "$ZIEL" | cut -f1))"
echo "Hinweis: Nach einem neuen Auszug graphhopper/cache leeren, damit GraphHopper neu importiert."
