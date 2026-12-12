#!/usr/bin/env python3
"""Erzeugt eine Kopie des OSM-Auszugs mit einem zusätzlichen Doppeleintrag (für den P3-Nachweis).

Kopiert alle Objekte unverändert und fügt vor dem ersten Way einen neuen Node ein: gleicher Name und
gleiche Tags wie ein echtes Restaurant in Konstanz, ca. 30 m nördlich davon (neue ID -1).

Läuft im app-Container (braucht pyosmium):
    docker compose run --rm --no-deps -v "$PWD/scripts:/scripts:ro" -v "$PWD/data:/data_rw" app \\
        python /scripts/p3_dublette.py --ein /data/region.osm.pbf --aus /data_rw/konstanz_dublette.osm.pbf
(/data ist im app-Dienst nur lesend gemountet; die Ausgabe landet ebenfalls in data/.)
"""
import argparse
import math
import sys

import osmium

BBOX_KONSTANZ = (9.10, 47.64, 9.22, 47.72)  # lon_min, lat_min, lon_max, lat_max
ABSTAND_M = 30
NEUE_ID = -1


def vorlage_finden(datei, name):
    """Erstes amenity=restaurant-Node in Konstanz (optional mit bestimmtem Namen)."""
    for n in osmium.FileProcessor(datei, osmium.osm.NODE).with_filter(osmium.filter.KeyFilter("amenity")):
        lon, lat = n.location.lon, n.location.lat
        if (n.tags.get("amenity") == "restaurant" and n.tags.get("name")
                and BBOX_KONSTANZ[0] <= lon <= BBOX_KONSTANZ[2] and BBOX_KONSTANZ[1] <= lat <= BBOX_KONSTANZ[3]
                and (name is None or n.tags.get("name") == name)):
            return n.id, dict(n.tags), lon, lat
    sys.exit(f"Kein passendes Restaurant in Konstanz gefunden (Name: {name}).")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ein", required=True)
    parser.add_argument("--aus", required=True)
    parser.add_argument("--name", help="Name des zu verdoppelnden Restaurants (Standard: erstes in Konstanz)")
    args = parser.parse_args()

    vorlage_id, tags, lon, lat = vorlage_finden(args.ein, args.name)
    neu_lat = lat + math.degrees(ABSTAND_M / 6_371_008.8)  # 30 m nach Norden
    print(f"Vorlage node/{vorlage_id} „{tags['name']}“ bei {lat:.7f}, {lon:.7f}")
    print(f"Doppeleintrag node/{NEUE_ID} bei {neu_lat:.7f}, {lon:.7f} (≈ {ABSTAND_M} m nördlich)")

    eingefuegt = False
    with osmium.SimpleWriter(args.aus, overwrite=True) as schreiber:
        for objekt in osmium.FileProcessor(args.ein):
            if not eingefuegt and not objekt.is_node():
                schreiber.add_node(osmium.osm.mutable.Node(id=NEUE_ID, version=1, location=(lon, neu_lat), tags=tags))
                eingefuegt = True
            schreiber.add(objekt)
    print(f"Geschrieben: {args.aus}")


if __name__ == "__main__":
    main()
