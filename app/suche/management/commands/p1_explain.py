"""EXPLAIN ANALYZE der P1-Hauptabfrage (Standard: Worst Case ohne Filter, 5 km am Zentrum)."""
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import connection
from django.utils import timezone

from bestand.models import Gericht
from suche.logik import Filter, Suchanfrage, gericht_bedingung, restaurant_queryset

ZENTRUM = (47.6603, 9.1758)


class Command(BaseCommand):
    help = "Speichert EXPLAIN ANALYZE der Such-Hauptabfrage (und der Gericht-Abfrage) in ergebnisse/."

    def add_arguments(self, parser):
        parser.add_argument("--lat", type=float, default=ZENTRUM[0])
        parser.add_argument("--lon", type=float, default=ZENTRUM[1])
        parser.add_argument("--umkreis", type=float, default=5000)
        parser.add_argument("--ernaehrungsform")
        parser.add_argument("--ohne-allergene", default="")
        parser.add_argument("--datei", default="P1_explain.txt")

    def handle(self, *args, **opts):
        filter_ = Filter(
            ernaehrungsform=opts["ernaehrungsform"],
            ausgeschlossene_allergene=[a for a in opts["ohne_allergene"].split(",") if a],
        )
        anfrage = Suchanfrage(lat=opts["lat"], lon=opts["lon"], umkreis=opts["umkreis"], filter=filter_)
        haupt = restaurant_queryset(anfrage)
        ids = list(haupt.values_list("pk", flat=True))
        # entspricht der Prefetch-Abfrage für Gerichte (über die Speisekarten der Treffer)
        gerichte = Gericht.objects.filter(
            gericht_bedingung(filter_, timezone.localdate()), speisekarte__restaurant_id__in=ids
        ).order_by("pk")

        teile = [
            f"Anfrage: lat={anfrage.lat} lon={anfrage.lon} umkreis={anfrage.umkreis} filter={filter_}",
            f"Treffer (Restaurants): {len(ids)}",
            f"PostgreSQL: {connection.cursor().connection.info.server_version}",
            "",
            "=== Hauptabfrage (Restaurants) – SQL ===",
            str(haupt.query),
            "",
            "=== Hauptabfrage – EXPLAIN (ANALYZE, BUFFERS) ===",
            haupt.explain(analyze=True, buffers=True),
            "",
            "=== Gericht-Abfrage (Prefetch, vereinfacht über restaurant_id) – EXPLAIN (ANALYZE, BUFFERS) ===",
            gerichte.explain(analyze=True, buffers=True),
            "",
        ]
        ziel = Path(settings.ERGEBNISSE_DIR) / opts["datei"]
        ziel.write_text("\n".join(teile), encoding="utf-8")
        self.stdout.write(self.style.SUCCESS(f"Geschrieben: {ziel}"))
        self.stdout.write("\n".join(teile[:3]))
