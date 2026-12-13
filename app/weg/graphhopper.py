"""GraphHopperAdapter: konkrete Umsetzung der Routenberechnung über die GraphHopper-HTTP-API.

Ein Anbieterwechsel betrifft nur diese Datei (bzw. einen neuen Adapter).
"""
import json
import socket
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from urllib.parse import urlencode

from bestand.models import Fortbewegungsart

from .luftlinie import haversine_m
from .routenberechnung import (
    Koordinate,
    PunktNichtRoutbar,
    RoutenrechnerNichtErreichbar,
    Wegergebnis,
)

# Fortbewegungsart → GraphHopper-Profil (graphhopper/config.yml)
PROFILE = {
    Fortbewegungsart.ZU_FUSS: "foot",
    Fortbewegungsart.MIT_FAHRZEUG: "car",
}

# Gesamtfrist für Verbindung UND Antwort zusammen. 0,9 s statt 1,0 s, damit die gesamte
# Antwort (inkl. Django, DB-Abfrage und Luftlinie, ca. 40 ms) beim Ausfall unter 1 s bleibt.
DEADLINE_S = 0.9

# GraphHopper rastet Punkte auf die nächste Straße ein, notfalls kilometerweit (z. B. Punkte im See).
# Liegt der eingerastete Start/Ziel weiter als diese Grenze vom angefragten Punkt, gilt er als nicht routbar.
# Gemessen an echten Zielen in Konstanz: zu Fuß ≤ 33 m, mit Fahrzeug ≤ 107 m (Fußgängerzonen, Plätze).
EINRAST_MAX_M = {
    Fortbewegungsart.ZU_FUSS: 200,
    Fortbewegungsart.MIT_FAHRZEUG: 300,
}

# Threads für die HTTP-Aufrufe; ein hängender Aufruf belegt seinen Thread höchstens bis zum Socket-Timeout
_ausfuehrer = ThreadPoolExecutor(max_workers=16, thread_name_prefix="graphhopper")


class GraphHopperAdapter:
    """Routenberechnung mit selbst betriebenem GraphHopper."""

    quelle = "graphhopper"

    def __init__(self, basis_url, deadline_s=DEADLINE_S):
        self.basis_url = basis_url.rstrip("/")
        self.deadline_s = deadline_s

    def url(self, start, ziel, art):
        parameter = [
            ("point", f"{start.lat},{start.lon}"),
            ("point", f"{ziel.lat},{ziel.lon}"),
            ("profile", PROFILE[art]),
            ("points_encoded", "false"),
            ("locale", "de"),
            ("instructions", "false"),
        ]
        return f"{self.basis_url}/route?{urlencode(parameter)}"

    def _abrufen(self, url):
        """Blockierender HTTP-Aufruf; liefert (status, json). Läuft in einem Hilfs-Thread."""
        try:
            # Socket-Timeout zusätzlich, damit hängende Threads nicht ewig weiterlaufen
            with urllib.request.urlopen(url, timeout=self.deadline_s) as antwort:
                return antwort.status, json.loads(antwort.read())
        except urllib.error.HTTPError as fehler:
            try:
                inhalt = json.loads(fehler.read())
            except ValueError:
                inhalt = {}
            return fehler.code, inhalt

    def weg_berechnen(self, start: Koordinate, ziel: Koordinate, art) -> Wegergebnis:
        url = self.url(start, ziel, art)
        zukunft = _ausfuehrer.submit(self._abrufen, url)
        try:
            status, inhalt = zukunft.result(timeout=self.deadline_s)
        except FutureTimeout:
            zukunft.cancel()
            raise RoutenrechnerNichtErreichbar(f"keine Antwort innerhalb von {self.deadline_s} s") from None
        except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, OSError, ValueError) as fehler:
            raise RoutenrechnerNichtErreichbar(f"{type(fehler).__name__}: {fehler}") from fehler

        if status >= 500:
            raise RoutenrechnerNichtErreichbar(f"HTTP {status}")
        if status == 400:
            raise PunktNichtRoutbar(inhalt.get("message", "HTTP 400"))
        if status != 200:
            raise RoutenrechnerNichtErreichbar(f"unerwarteter Status HTTP {status}")
        ergebnis = self._umsetzen(inhalt)
        self._einrasten_pruefen(inhalt, start, ziel, art)
        return ergebnis

    @staticmethod
    def _einrasten_pruefen(inhalt, start, ziel, art):
        """Wirft PunktNichtRoutbar, wenn Start oder Ziel zu weit entfernt eingerastet wurde."""
        eingerastet = inhalt["paths"][0].get("snapped_waypoints", {}).get("coordinates")
        if not eingerastet or len(eingerastet) < 2:
            return  # ältere/abweichende Antwort ohne Einrastpunkte: keine Prüfung möglich
        grenze = EINRAST_MAX_M[art]
        for name, punkt, (lon, lat) in (("Start", start, eingerastet[0]), ("Ziel", ziel, eingerastet[-1])):
            abstand = haversine_m(punkt, Koordinate(lat=lat, lon=lon))
            if abstand > grenze:
                raise PunktNichtRoutbar(f"{name} {abstand:.0f} m neben der nächsten Straße (Grenze {grenze} m)")

    def _umsetzen(self, inhalt):
        """GraphHopper-Antwort → Wegergebnis (Meter, Minuten, Wegpunkte)."""
        try:
            pfad = inhalt["paths"][0]
            koordinaten = pfad["points"]["coordinates"]  # GeoJSON: [lon, lat]
            wegpunkte = [Koordinate(lat=k[1], lon=k[0]) for k in koordinaten]
            if len(wegpunkte) < 2:
                raise PunktNichtRoutbar("Weg mit weniger als 2 Wegpunkten")
            return Wegergebnis(
                entfernung_m=float(pfad["distance"]),
                dauer_min=float(pfad["time"]) / 60_000,  # GraphHopper liefert Millisekunden
                wegpunkte=wegpunkte,
                quelle=self.quelle,
            )
        except (KeyError, IndexError, TypeError) as fehler:
            raise RoutenrechnerNichtErreichbar(f"unerwartete Antwort: {fehler!r}") from fehler
