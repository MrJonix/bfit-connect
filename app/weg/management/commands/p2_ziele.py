"""Legt 10 Messziele (Restaurants an festen Orten im Stadtgebiet Konstanz) an und gibt ihre IDs als JSON aus.

Idempotent: Die Ziele hängen über einen Datenbezug an der Quelle „P2-Messziele“ und werden
bei erneutem Aufruf wiederverwendet. Die Generator-Testdaten bleiben unberührt.
"""
import json
from datetime import timedelta

from django.contrib.gis.geos import Point
from django.core.management.base import BaseCommand
from django.db import transaction

from bestand.models import Datenbezug, ExterneDatenquelle, Restaurant

QUELLE = "P2-Messziele"
QUELLE_RANG = 98

# (Kennung, Name, lat, lon) – Orte an Straßen im Stadtgebiet (Kartenausschnitt Reg.-Bez. Freiburg)
ZIELE = [
    ("altstadt-marktstaette", "P2-Ziel Altstadt Marktstätte", 47.6597, 9.1754),
    ("altstadt-muensterplatz", "P2-Ziel Altstadt Münsterplatz", 47.6632, 9.1758),
    ("paradies", "P2-Ziel Paradies", 47.6612, 9.1665),
    ("petershausen-zaehringerplatz", "P2-Ziel Petershausen Zähringerplatz", 47.6706, 9.1832),
    ("petershausen-bahnhof", "P2-Ziel Petershausen Bahnhof", 47.6729, 9.1808),
    ("universitaet", "P2-Ziel Universität", 47.6894, 9.1866),
    ("wollmatingen", "P2-Ziel Wollmatingen", 47.6880, 9.1450),
    ("fuerstenberg", "P2-Ziel Fürstenberg", 47.6745, 9.1640),
    ("allmannsdorf", "P2-Ziel Allmannsdorf", 47.6820, 9.2030),
    ("staad", "P2-Ziel Staad Fährhafen", 47.6815, 9.2130),
]


class Command(BaseCommand):
    help = "Legt die 10 festen P2-Messziele an (idempotent) und gibt sie als JSON aus."

    @transaction.atomic
    def handle(self, *args, **opts):
        quelle, _ = ExterneDatenquelle.objects.get_or_create(
            bezeichnung=QUELLE, defaults={"rang": QUELLE_RANG, "erlaubte_speicherdauer": timedelta(days=3650)}
        )
        ausgabe = []
        for kennung, name, lat, lon in ZIELE:
            bezug = Datenbezug.objects.filter(quelle=quelle, externe_kennung=kennung).select_related("restaurant").first()
            if bezug:
                r = bezug.restaurant
                r.name, r.lage = name, Point(lon, lat, srid=4326)
                r.save(update_fields=["name", "lage"])
            else:
                r = Restaurant.objects.create(name=name, lage=Point(lon, lat, srid=4326), ort="Konstanz")
                Datenbezug.objects.create(restaurant=r, quelle=quelle, externe_kennung=kennung)
            ausgabe.append({"restaurant_id": r.pk, "kennung": kennung, "name": name, "lat": lat, "lon": lon})
        self.stdout.write(json.dumps(ausgabe, ensure_ascii=False))
