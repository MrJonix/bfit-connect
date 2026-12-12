"""P1: Ablauf SF-07 „Suchanfrage beantworten“ (ohne HTTP, damit direkt testbar).

Suchanfrage, Filter und Treffer werden nicht gespeichert (siehe Fachklassenmodell).
Datenbankzugriff: höchstens 3 SQL-Abfragen je Suche
  1. Restaurants im Umkreis inkl. Filter, Entfernung und Anzahl veganer Gerichte
  2. Speisekarten der Treffer (Prefetch)
  3. passende Gerichte der Treffer (Prefetch mit gefiltertem Queryset)
"""
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from django.contrib.gis.db.models.functions import Distance
from django.contrib.gis.geos import Point
from django.contrib.gis.measure import D
from django.db.models import Count, Exists, F, IntegerField, OuterRef, Prefetch, Q, Subquery, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from bestand.models import (
    Allergen,
    Ernaehrungsform,
    Gericht,
    Kueche,
    Oeffnungszeit,
    Preisniveau,
    Restaurant,
    Speisekarte,
    Wochentag,
)

UMKREIS_STANDARD_M = 1000
UMKREIS_MAX_M = 5000

# Ernährungsform des Filters → akzeptierte Ernährungsformen der Gerichte
AKZEPTIERTE_FORMEN = {
    Ernaehrungsform.VEGAN: [Ernaehrungsform.VEGAN],
    Ernaehrungsform.VEGETARISCH: [Ernaehrungsform.VEGAN, Ernaehrungsform.VEGETARISCH],
    # omnivor schließt nichts aus
    Ernaehrungsform.OMNIVOR: [Ernaehrungsform.VEGAN, Ernaehrungsform.VEGETARISCH, Ernaehrungsform.OMNIVOR],
}

# datetime.weekday() → Wochentag
WOCHENTAGE = list(Wochentag.values)  # montag … sonntag


class Suchfehler(ValueError):
    """Ungültige Suchanfrage; die Meldung ist deutsch und für den Aufrufer bestimmt."""


def _pruefe_werte(werte, erlaubt, bezeichnung):
    unbekannt = [w for w in werte if w not in erlaubt]
    if unbekannt:
        raise Suchfehler(
            f"Unbekannte Angabe für {bezeichnung}: {', '.join(unbekannt)}. "
            f"Erlaubt: {', '.join(erlaubt)}."
        )


@dataclass(frozen=True)
class Filter:
    """Filter einer Suchanfrage. Alle Angaben optional; ein leerer Filter schränkt nicht ein."""

    preisniveaus: frozenset = frozenset()
    ernaehrungsform: str | None = None
    ausgeschlossene_allergene: frozenset = frozenset()
    bevorzugte_kuechen: frozenset = frozenset()
    abgelehnte_kuechen: frozenset = frozenset()
    nur_geoeffnete: bool = False

    def __post_init__(self):
        for name in ("preisniveaus", "ausgeschlossene_allergene", "bevorzugte_kuechen", "abgelehnte_kuechen"):
            object.__setattr__(self, name, frozenset(getattr(self, name)))
        _pruefe_werte(self.preisniveaus, Preisniveau.values, "preisniveau")
        _pruefe_werte(self.ausgeschlossene_allergene, Allergen.values, "Allergen")
        _pruefe_werte(self.bevorzugte_kuechen, Kueche.values, "kueche")
        _pruefe_werte(self.abgelehnte_kuechen, Kueche.values, "ohne_kueche")
        if self.ernaehrungsform is not None:
            _pruefe_werte([self.ernaehrungsform], Ernaehrungsform.values, "ernaehrungsform")
        doppelt = self.bevorzugte_kuechen & self.abgelehnte_kuechen
        if doppelt:
            raise Suchfehler(
                "Bevorzugte und abgelehnte Küchen müssen verschieden sein; "
                f"doppelt angegeben: {', '.join(sorted(doppelt))}."
            )

    @property
    def hat_gericht_filter(self):
        return self.ernaehrungsform is not None or bool(self.ausgeschlossene_allergene)


@dataclass(frozen=True)
class Suchanfrage:
    """standort (Pflicht), umkreis in m (> 0, ≤ 5000), zeitpunkt (Standard: jetzt)."""

    lat: float
    lon: float
    umkreis: float = UMKREIS_STANDARD_M
    zeitpunkt: datetime | None = None
    filter: Filter = field(default_factory=Filter)

    def __post_init__(self):
        if not -90 <= self.lat <= 90:
            raise Suchfehler("lat muss zwischen -90 und 90 liegen.")
        if not -180 <= self.lon <= 180:
            raise Suchfehler("lon muss zwischen -180 und 180 liegen.")
        if not 0 < self.umkreis <= UMKREIS_MAX_M:
            raise Suchfehler(f"umkreis muss größer als 0 und höchstens {UMKREIS_MAX_M} m sein.")
        if self.zeitpunkt is None:
            object.__setattr__(self, "zeitpunkt", timezone.now())
        elif timezone.is_naive(self.zeitpunkt):
            # ohne Zeitzone: Ortszeit (Europe/Berlin)
            object.__setattr__(self, "zeitpunkt", timezone.make_aware(self.zeitpunkt))

    @property
    def standort(self):
        return Point(self.lon, self.lat, srid=4326)


@dataclass
class Treffer:
    """Ergebnis einer Suche (nicht gespeichert)."""

    restaurant: Restaurant
    entfernung: float  # Meter
    passende_gerichte: list


# --------------------------------------------------------------------------- Bausteine

def gericht_bedingung(filter_, heute):
    """Q-Objekt für Gerichte, die zum Gericht-Filter passen (leer: alle)."""
    bedingung = Q()
    if filter_.ernaehrungsform is not None:
        bedingung &= Q(ernaehrungsform__in=AKZEPTIERTE_FORMEN[filter_.ernaehrungsform])
    if filter_.ausgeschlossene_allergene:
        # fehlende oder veraltete Allergenangabe schließt bei Allergenfilter aus
        bedingung &= (
            ~Q(allergene__overlap=sorted(filter_.ausgeschlossene_allergene))
            & Q(allergene_angegeben=True)
            & Q(zuletzt_bestaetigt_am__gte=heute - Gericht.PFLEGEINTERVALL)
        )
    return bedingung


def geoeffnet_bedingung(zeitpunkt):
    """Q-Objekt für Öffnungszeiten, die den Zeitpunkt enthalten („bis vor von“ = endet am Folgetag)."""
    lokal = timezone.localtime(zeitpunkt)
    uhrzeit = lokal.time().replace(tzinfo=None)
    heute = WOCHENTAGE[lokal.weekday()]
    gestern = WOCHENTAGE[(lokal.weekday() - 1) % 7]

    # von ≤ t < bis impliziert von < bis, also eine normale Öffnungszeit am selben Tag
    tagsueber = Q(tag=heute, von__lte=uhrzeit, bis__gt=uhrzeit)
    ueber_mitternacht_beginn = Q(tag=heute, bis__lt=F("von"), von__lte=uhrzeit)
    ueber_mitternacht_ende = Q(tag=gestern, bis__lt=F("von"), bis__gt=uhrzeit)
    return tagsueber | ueber_mitternacht_beginn | ueber_mitternacht_ende


def restaurant_queryset(anfrage, heute=None):
    """Hauptabfrage: Restaurants im Umkreis mit allen Restaurant- und Gericht-Filtern, nach Entfernung."""
    heute = heute or timezone.localdate()
    f = anfrage.filter
    standort = anfrage.standort

    qs = Restaurant.objects.filter(lage__dwithin=(standort, D(m=anfrage.umkreis)))

    # fehlende Angabe schließt nicht aus: Restaurant ohne preisniveau bleibt drin
    if f.preisniveaus:
        qs = qs.filter(Q(preisniveau__in=sorted(f.preisniveaus)) | Q(preisniveau__isnull=True))
    if f.bevorzugte_kuechen:
        qs = qs.filter(kuechen__overlap=sorted(f.bevorzugte_kuechen))
    if f.abgelehnte_kuechen:
        qs = qs.exclude(kuechen__overlap=sorted(f.abgelehnte_kuechen))
    if f.nur_geoeffnete:
        qs = qs.filter(Exists(
            Oeffnungszeit.objects.filter(geoeffnet_bedingung(anfrage.zeitpunkt), restaurant=OuterRef("pk"))
        ))
    if f.hat_gericht_filter:
        qs = qs.filter(Exists(
            Gericht.objects.filter(gericht_bedingung(f, heute), speisekarte__restaurant=OuterRef("pk"))
        ))

    vegane = (
        Gericht.objects.filter(speisekarte__restaurant=OuterRef("pk"), ernaehrungsform=Ernaehrungsform.VEGAN)
        .order_by()
        .values("speisekarte__restaurant")
        .annotate(anzahl=Count("pk"))
        .values("anzahl")
    )
    return (
        qs.annotate(
            entfernung=Distance("lage", standort),
            anzahl_vegane_gerichte=Coalesce(Subquery(vegane, output_field=IntegerField()), Value(0)),
        )
        .order_by("entfernung", "pk")
    )


def suchanfrage_beantworten(anfrage, heute=None):
    """SF-07: liefert die Treffer zur Suchanfrage, sortiert nach Entfernung."""
    heute = heute or timezone.localdate()
    gerichte = Gericht.objects.filter(gericht_bedingung(anfrage.filter, heute)).order_by("pk")
    qs = restaurant_queryset(anfrage, heute).prefetch_related(
        Prefetch(
            "speisekarten",
            queryset=Speisekarte.objects.order_by("pk").prefetch_related(
                Prefetch("gerichte", queryset=gerichte, to_attr="passende_gerichte")
            ),
            to_attr="geladene_speisekarten",
        )
    )
    return [
        Treffer(
            restaurant=r,
            entfernung=r.entfernung.m,
            passende_gerichte=[g for k in r.geladene_speisekarten for g in k.passende_gerichte],
        )
        for r in qs
    ]
