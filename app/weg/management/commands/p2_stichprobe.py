"""Zuverlässigkeits-Stichprobe für P2: Weg vom Start zu allen Restaurants im Umkreis (Standard 5 km).

Nutzt den echten Ablauf (weganfrage_beantworten) gegen den laufenden GraphHopper und schreibt
Zählungen und Abstände nach ergebnisse/P2_stichprobe_<datum-uhrzeit>.json.
"""
import json
import statistics
import time
from datetime import datetime

from django.conf import settings
from django.contrib.gis.geos import Point
from django.contrib.gis.measure import D
from django.core.management.base import BaseCommand

from bestand.models import Fortbewegungsart, Restaurant
from weg.graphhopper import EINRAST_MAX_M
from weg.logik import weganfrage_beantworten
from weg.luftlinie import haversine_m
from weg.routenberechnung import Koordinate

BAHNHOF = (47.6586, 9.1772)


class Command(BaseCommand):
    help = "Prüft Wege zu allen Restaurants im Umkreis und zählt GraphHopper-Wege und Ersatzfälle."

    def add_arguments(self, parser):
        parser.add_argument("--lat", type=float, default=BAHNHOF[0])
        parser.add_argument("--lon", type=float, default=BAHNHOF[1])
        parser.add_argument("--umkreis", type=float, default=5000, help="Meter")

    def handle(self, *args, **opts):
        start = Koordinate(opts["lat"], opts["lon"])
        restaurants = list(Restaurant.objects.filter(
            lage__dwithin=(Point(start.lon, start.lat, srid=4326), D(m=opts["umkreis"]))
        ).order_by("pk"))

        ergebnis = {
            "zeitstempel": datetime.now().astimezone().isoformat(),
            "start": {"lat": start.lat, "lon": start.lon},
            "umkreis_m": opts["umkreis"],
            "anzahl_restaurants": len(restaurants),
            "einrast_max_m": {str(k): v for k, v in EINRAST_MAX_M.items()},
            "je_art": {},
        }
        for art in Fortbewegungsart:
            zaehler, ziel_abstaende, dauern, beispiele = {}, [], [], {}
            for r in restaurants:
                beginn = time.perf_counter()
                weg = weganfrage_beantworten(start, r, art)
                dauern.append((time.perf_counter() - beginn) * 1000)
                schluessel = f"{weg.quelle}/{weg.hinweis or '-'}"
                zaehler[schluessel] = zaehler.get(schluessel, 0) + 1
                beispiele.setdefault(schluessel, []).append(r.pk)
                if weg.quelle == "graphhopper":
                    ziel = Koordinate(r.lage.y, r.lage.x)
                    ziel_abstaende.append(haversine_m(ziel, weg.wegpunkte[-1]))
            ergebnis["je_art"][str(art)] = {
                "quellen": zaehler,
                "beispiel_restaurant_ids": {k: v[:5] for k, v in beispiele.items()},
                "wegende_zum_restaurant_m": {
                    "median": round(statistics.median(ziel_abstaende), 1) if ziel_abstaende else None,
                    "max": round(max(ziel_abstaende), 1) if ziel_abstaende else None,
                },
                "antwortzeit_ms": {"median": round(statistics.median(dauern), 1), "max": round(max(dauern), 1)},
            }
            self.stdout.write(f"{art}: {zaehler}  Wegende→Restaurant {ergebnis['je_art'][str(art)]['wegende_zum_restaurant_m']}"
                              f"  Zeit {ergebnis['je_art'][str(art)]['antwortzeit_ms']}")

        ziel = settings.ERGEBNISSE_DIR / f"P2_stichprobe_{datetime.now():%Y-%m-%d_%H-%M-%S}.json"
        ziel.write_text(json.dumps(ergebnis, ensure_ascii=False, indent=2), encoding="utf-8")
        self.stdout.write(self.style.SUCCESS(f"{len(restaurants)} Restaurants im Umkreis. Geschrieben: {ziel}"))
