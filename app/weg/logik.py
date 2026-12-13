"""P2: Ablauf SF-08 „Weganfrage beantworten“ (ohne HTTP, damit direkt testbar)."""
from dataclasses import dataclass

from django.conf import settings

from bestand.models import Fortbewegungsart, Restaurant

from .graphhopper import GraphHopperAdapter
from .luftlinie import LuftlinienErsatz
from .routenberechnung import (
    Koordinate,
    PunktNichtRoutbar,
    Routenberechnung,
    RoutenrechnerNichtErreichbar,
)

# Hinweise in der Antwort, wenn der Ersatz greift
HINWEIS_NICHT_ERREICHBAR = "routenrechner_nicht_erreichbar"
HINWEIS_NICHT_ROUTBAR = "punkt_nicht_routbar"


@dataclass(frozen=True)
class Weg:
    """Weg (nicht gespeichert): start = erster Wegpunkt, ziel = Restaurant."""

    start: Koordinate
    ziel: Restaurant
    fortbewegungsart: str
    entfernung_m: float
    dauer_min: float
    wegpunkte: list
    quelle: str
    hinweis: str | None = None


def routenberechnung_standard() -> Routenberechnung:
    """Konfigurierte Routenberechnung (Anbieterwechsel: nur hier und im Adapter)."""
    return GraphHopperAdapter(settings.GRAPHHOPPER_URL)


def weganfrage_beantworten(start: Koordinate, restaurant: Restaurant, art=Fortbewegungsart.ZU_FUSS,
                           routenberechnung: Routenberechnung | None = None,
                           ersatz: Routenberechnung | None = None) -> Weg:
    """SF-08: Weg vom Standort zum Restaurant; fällt der Routenrechner aus, Luftlinie als Ersatz."""
    routenberechnung = routenberechnung or routenberechnung_standard()
    ersatz = ersatz or LuftlinienErsatz()
    ziel = Koordinate(lat=restaurant.lage.y, lon=restaurant.lage.x)

    hinweis = None
    try:
        ergebnis = routenberechnung.weg_berechnen(start, ziel, art)
    except PunktNichtRoutbar:
        hinweis = HINWEIS_NICHT_ROUTBAR
    except RoutenrechnerNichtErreichbar:
        hinweis = HINWEIS_NICHT_ERREICHBAR
    if hinweis:
        ergebnis = ersatz.weg_berechnen(start, ziel, art)

    return Weg(
        start=ergebnis.wegpunkte[0],
        ziel=restaurant,
        fortbewegungsart=str(art),
        entfernung_m=ergebnis.entfernung_m,
        dauer_min=ergebnis.dauer_min,
        wegpunkte=ergebnis.wegpunkte,
        quelle=ergebnis.quelle,
        hinweis=hinweis,
    )
