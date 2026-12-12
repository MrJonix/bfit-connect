"""Phase 1 des Übernahmelaufs: OSM-Datei komplett lesen und in eine Liste im Speicher überführen.

Jeder Lesefehler (Datei fehlt, falsches Format, abgeschnittene Datei) führt zu einem Lesefehler,
bevor irgendetwas in die Datenbank geschrieben wird.
"""
from dataclasses import dataclass, field
from pathlib import Path

import osmium
from django.contrib.gis.geos import LinearRing, LineString, Point, Polygon

from bestand.models import Ernaehrungsform, Kueche

# OSM amenity-Werte, die als Restaurant übernommen werden
AMENITIES = {"restaurant", "cafe", "fast_food"}

# OSM cuisine → Kueche (alles andere → sonstige)
KUECHEN = {
    "italian": Kueche.ITALIENISCH, "pizza": Kueche.ITALIENISCH,
    "german": Kueche.DEUTSCH, "regional": Kueche.DEUTSCH,
    "greek": Kueche.GRIECHISCH,
    "turkish": Kueche.TUERKISCH, "kebab": Kueche.TUERKISCH,
    "spanish": Kueche.SPANISCH,
    "french": Kueche.FRANZOESISCH,
    "indian": Kueche.INDISCH,
    "chinese": Kueche.CHINESISCH,
    "japanese": Kueche.JAPANISCH, "sushi": Kueche.JAPANISCH,
    "thai": Kueche.THAILAENDISCH,
    "vietnamese": Kueche.VIETNAMESISCH,
    "mexican": Kueche.MEXIKANISCH,
    "american": Kueche.AMERIKANISCH, "burger": Kueche.AMERIKANISCH,
}
DIAET_JA = {"yes", "only"}


class Lesefehler(Exception):
    """Die Datei konnte nicht vollständig und fehlerfrei gelesen werden."""


@dataclass(frozen=True)
class Bbox:
    """Rechteck in WGS84: lon_min, lat_min, lon_max, lat_max."""

    lon_min: float
    lat_min: float
    lon_max: float
    lat_max: float

    @classmethod
    def aus_text(cls, text):
        try:
            werte = [float(t) for t in text.split(",")]
        except ValueError:
            raise ValueError(f"bbox „{text}“ ist ungültig (erwartet: lon_min,lat_min,lon_max,lat_max).") from None
        if len(werte) != 4 or not (werte[0] < werte[2] and werte[1] < werte[3]):
            raise ValueError(f"bbox „{text}“ ist ungültig (erwartet: lon_min,lat_min,lon_max,lat_max).")
        return cls(*werte)

    def enthaelt(self, lon, lat):
        return self.lon_min <= lon <= self.lon_max and self.lat_min <= lat <= self.lat_max

    def als_polygon(self):
        return Polygon.from_bbox((self.lon_min, self.lat_min, self.lon_max, self.lat_max))


@dataclass
class OsmRestaurant:
    """Ein gelesenes OSM-Objekt mit den Feldern für Restaurant, Speisekarte und Datenbezug."""

    externe_kennung: str  # "node/<id>" oder "way/<id>"
    name: str
    lon: float
    lat: float
    strasse: str = ""
    hausnummer: str = ""
    postleitzahl: str = ""
    ort: str = ""
    kuechen: list = field(default_factory=list)
    angebot: list = field(default_factory=list)
    website: str = ""


@dataclass
class Leseergebnis:
    restaurants: list
    uebersprungen_ohne_lage: int = 0
    stand: str | None = None  # Datenstand aus dem Dateikopf (osmosis_replication_timestamp)


def kuechen_abbilden(cuisine):
    """'italian;pizza;vegan' → ['italienisch', 'sonstige'] (Reihenfolge wie in OSM, ohne Doppelte)."""
    ergebnis = []
    for teil in (cuisine or "").split(";"):
        teil = teil.strip().lower()
        if not teil:
            continue
        kueche = KUECHEN.get(teil, Kueche.SONSTIGE).value
        if kueche not in ergebnis:
            ergebnis.append(kueche)
    return ergebnis


def angebot_abbilden(tags):
    angebot = []
    if tags.get("diet:vegan") in DIAET_JA:
        angebot.append(Ernaehrungsform.VEGAN.value)
    if tags.get("diet:vegetarian") in DIAET_JA:
        angebot.append(Ernaehrungsform.VEGETARISCH.value)
    return angebot


def _schwerpunkt(way):
    """Schwerpunkt eines Ways (geschlossen: Fläche, sonst Linie) als (lon, lat)."""
    koordinaten = [(n.lon, n.lat) for n in way.nodes]
    if len(koordinaten) >= 4 and koordinaten[0] == koordinaten[-1]:
        geometrie = Polygon(LinearRing(koordinaten, srid=4326), srid=4326)
    elif len(koordinaten) >= 2:
        geometrie = LineString(koordinaten, srid=4326)
    else:
        geometrie = Point(koordinaten[0], srid=4326)
    schwerpunkt = geometrie.centroid
    return schwerpunkt.x, schwerpunkt.y


def _restaurant_aus(objekt, kennung, lon, lat):
    tags = objekt.tags
    return OsmRestaurant(
        externe_kennung=kennung,
        name=tags.get("name").strip()[:200],
        lon=lon,
        lat=lat,
        strasse=tags.get("addr:street", "")[:200],
        hausnummer=tags.get("addr:housenumber", "")[:20],
        postleitzahl=tags.get("addr:postcode", "")[:10],
        ort=tags.get("addr:city", "")[:100],
        kuechen=kuechen_abbilden(tags.get("cuisine")),
        angebot=angebot_abbilden(tags),
        website=(tags.get("website") or tags.get("contact:website") or "")[:500],
    )


def _datenstand(pfad):
    try:
        kopf = osmium.io.Reader(str(pfad), osmium.osm.osm_entity_bits.NOTHING).header()
        return kopf.get("osmosis_replication_timestamp") or None
    except Exception:  # Dateikopf ist nur Zusatzinformation; Lesefehler fängt das eigentliche Lesen
        return None


def datei_lesen(pfad, bbox=None):
    """Liest alle Restaurants (Nodes und Ways) aus der Datei. Wirft Lesefehler bei jedem Problem."""
    pfad = Path(pfad)
    if not pfad.is_file():
        raise Lesefehler(f"Datei „{pfad}“ nicht gefunden.")

    restaurants, ohne_lage = [], 0
    try:
        verarbeitung = (
            osmium.FileProcessor(str(pfad), osmium.osm.NODE | osmium.osm.WAY)
            .with_locations()  # Location-Cache: Koordinaten der Way-Knoten
            .with_filter(osmium.filter.KeyFilter("amenity"))
        )
        for objekt in verarbeitung:
            tags = objekt.tags
            if tags.get("amenity") not in AMENITIES or not (tags.get("name") or "").strip():
                continue
            if objekt.is_node():
                if not objekt.location.valid():
                    ohne_lage += 1
                    continue
                lon, lat, kennung = objekt.location.lon, objekt.location.lat, f"node/{objekt.id}"
            elif objekt.is_way():
                try:
                    lon, lat = _schwerpunkt(objekt)
                except (osmium.InvalidLocationError, IndexError, ValueError):
                    ohne_lage += 1  # Knoten außerhalb des Auszugs
                    continue
                kennung = f"way/{objekt.id}"
            else:
                continue
            if bbox is None or bbox.enthaelt(lon, lat):
                restaurants.append(_restaurant_aus(objekt, kennung, lon, lat))
    except Lesefehler:
        raise
    except Exception as fehler:  # libosmium meldet Format- und Kürzungsfehler als RuntimeError o. Ä.
        raise Lesefehler(f"Datei „{pfad.name}“ ist fehlerhaft: {fehler}") from fehler

    return Leseergebnis(restaurants=restaurants, uebersprungen_ohne_lage=ohne_lage, stand=_datenstand(pfad))
