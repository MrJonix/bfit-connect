"""LuftlinienErsatz: Ersatzweg, wenn der Routenrechner keinen Weg liefert."""
import math

from bestand.models import Fortbewegungsart

from .routenberechnung import Koordinate, Wegergebnis

# mittlerer Erdradius (IUGG), Genauigkeit der Kugelnäherung hier ±0,5 %
ERDRADIUS_M = 6_371_008.8

# angenommene Durchschnittsgeschwindigkeiten für die Dauerschätzung
GESCHWINDIGKEIT_KMH = {
    Fortbewegungsart.ZU_FUSS: 4.5,        # übliche Gehgeschwindigkeit
    Fortbewegungsart.MIT_FAHRZEUG: 30.0,  # Stadtverkehr inkl. Ampeln
}


def haversine_m(a: Koordinate, b: Koordinate) -> float:
    """Großkreisentfernung zweier Punkte auf der Erdkugel in Metern."""
    phi1, phi2 = math.radians(a.lat), math.radians(b.lat)
    dphi = phi2 - phi1
    dlambda = math.radians(b.lon - a.lon)
    h = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * ERDRADIUS_M * math.asin(math.sqrt(h))


class LuftlinienErsatz:
    """Routenberechnung ohne externes System; schlägt nie fehl."""

    quelle = "luftlinie"

    def weg_berechnen(self, start: Koordinate, ziel: Koordinate, art) -> Wegergebnis:
        entfernung = haversine_m(start, ziel)
        meter_pro_minute = GESCHWINDIGKEIT_KMH[art] * 1000 / 60
        return Wegergebnis(
            entfernung_m=entfernung,
            dauer_min=entfernung / meter_pro_minute,
            wegpunkte=[start, ziel],
            quelle=self.quelle,
        )
