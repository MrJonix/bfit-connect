"""Schnittstelle „Routenberechnung“ (Kapitel 7) – Abstraktion für externe Routenrechner.

Entkopplungsmuster: Der Ablauf SF-08 kennt nur diese Schnittstelle. Die konkrete Umsetzung
(GraphHopperAdapter) kann ausgetauscht werden, ohne den Ablauf zu ändern.
"""
from dataclasses import dataclass
from typing import Protocol

from bestand.models import Fortbewegungsart


@dataclass(frozen=True)
class Koordinate:
    """Punkt in WGS84."""

    lat: float
    lon: float


@dataclass(frozen=True)
class Wegergebnis:
    """Ergebnis einer Routenberechnung (nicht gespeichert)."""

    entfernung_m: float
    dauer_min: float
    wegpunkte: list  # [Koordinate, …], mindestens 2
    quelle: str      # z. B. "graphhopper", "luftlinie"


class Routenberechnungsfehler(Exception):
    """Basisklasse: Der Routenrechner konnte keinen Weg liefern."""


class RoutenrechnerNichtErreichbar(Routenberechnungsfehler):
    """Timeout, Verbindungsfehler oder Serverfehler (HTTP 5xx)."""


class PunktNichtRoutbar(Routenberechnungsfehler):
    """Der Routenrechner lehnt die Punkte ab (z. B. außerhalb des Kartenausschnitts, HTTP 400)."""


class Routenberechnung(Protocol):
    """Abstraktion: berechnet einen Weg oder wirft einen Routenberechnungsfehler."""

    def weg_berechnen(self, start: Koordinate, ziel: Koordinate, art: Fortbewegungsart) -> Wegergebnis: ...
