"""Übernahmelauf (SF-04): OSM-Auszug in den Bestand übernehmen.

    python manage.py uebernahme --datei /data/region.osm.pbf --quelle OpenStreetMap \\
        [--bbox 9.10,47.64,9.22,47.72] [--ganzer-auszug] [--speicherdauer-tage 30] [--trockenlauf]

Exit-Code 0 bei Erfolg, ≠ 0 bei Abbruch (Bestand unverändert).
"""
from django.core.management.base import BaseCommand, CommandError

from uebernahme.abgleich import QUELLE_OSM, Abbruch, uebernahmelauf
from uebernahme.lesen import Bbox, Lesefehler

# Stadtgebiet Konstanz (lon_min, lat_min, lon_max, lat_max)
BBOX_KONSTANZ = "9.10,47.64,9.22,47.72"


class Command(BaseCommand):
    help = "Übernimmt Restaurants aus einer OSM-Datei (.osm/.pbf) atomar in den Bestand."

    def add_arguments(self, parser):
        parser.add_argument("--datei", required=True)
        parser.add_argument("--quelle", default=QUELLE_OSM)
        parser.add_argument("--bbox", default=BBOX_KONSTANZ, help="lon_min,lat_min,lon_max,lat_max (Standard: Konstanz)")
        parser.add_argument("--ganzer-auszug", action="store_true", help="ohne bbox-Einschränkung")
        parser.add_argument("--speicherdauer-tage", type=int, default=30)
        parser.add_argument("--trockenlauf", action="store_true", help="am Ende zurückrollen")

    def handle(self, *args, **opts):
        try:
            bbox = None if opts["ganzer_auszug"] else Bbox.aus_text(opts["bbox"])
        except ValueError as fehler:
            raise CommandError(str(fehler)) from None
        try:
            z = uebernahmelauf(opts["datei"], opts["quelle"], bbox, opts["speicherdauer_tage"], opts["trockenlauf"])
        except (Lesefehler, Abbruch) as fehler:
            raise CommandError(f"Übernahmelauf abgebrochen, Bestand unverändert: {fehler}") from None
        except Exception as fehler:
            raise CommandError(f"Übernahmelauf abgebrochen (Rollback), Bestand unverändert: "
                               f"{type(fehler).__name__}: {fehler}") from None
        bereich = "ganzer Auszug" if bbox is None else f"bbox {opts['bbox']}"
        self.stdout.write(f"Übernahmelauf {opts['quelle']} aus {opts['datei']} ({bereich})")
        self.stdout.write(z.als_text())
        self.stdout.write(self.style.SUCCESS("Erfolgreich abgeschlossen." if not z.trockenlauf else "Trockenlauf beendet."))
