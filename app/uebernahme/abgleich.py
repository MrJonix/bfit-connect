"""Phase 2 des Übernahmelaufs (SF-04): gelesene Objekte in EINER Transaktion mit dem Bestand abgleichen.

Regeln (Fachklassenmodell):
- nur aktive Quellen werden abgerufen
- Betreiberangaben vor externen Angaben: Restaurants mit bestätigter Inhaberschaft behalten
  name, Adresse, kuechen, preisniveau und angebot; nur der Datenbezug wird erneuert
- Restaurant nur mit gültigem Datenbezug oder bestätigter Inhaberschaft
- Doppeleinträge werden nur markiert (moegliche_dublette_von), nicht zusammengeführt
"""
import time
from dataclasses import dataclass
from datetime import timedelta

from django.contrib.gis.geos import Point
from django.db import connection, transaction
from django.db.models import Count, Exists, OuterRef, Q
from django.utils import timezone

from bestand.models import (
    Datenbezug,
    ExterneDatenquelle,
    Inhaberschaft,
    Pruefstatus,
    Restaurant,
    Speisekarte,
)

from .lesen import datei_lesen

QUELLE_OSM = "OpenStreetMap"
RANG_OSM = 1
LIZENZHINWEIS_OSM = "© OpenStreetMap-Mitwirkende, Lizenz ODbL 1.0 (https://www.openstreetmap.org/copyright)"
DUBLETTEN_ABSTAND_M = 50
BATCH = 1000

# Felder, die bei bestätigter Inhaberschaft NICHT überschrieben werden (Betreiberangaben)
BETREIBERFELDER = ("name", "strasse", "hausnummer", "postleitzahl", "ort", "kuechen", "preisniveau", "angebot")
# Felder, die aus OSM aktualisiert werden (preisniveau liefert OSM nicht)
OSM_FELDER = ("name", "lage", "strasse", "hausnummer", "postleitzahl", "ort", "kuechen", "angebot")


class Abbruch(Exception):
    """Fachlicher Abbruch des Übernahmelaufs (Bestand bleibt unverändert)."""


class _Trockenlauf(Exception):
    """Interne Ausnahme, um am Ende eines Trockenlaufs zurückzurollen."""


@dataclass
class Zusammenfassung:
    gelesen: int = 0
    neu: int = 0
    aktualisiert: int = 0
    unveraendert: int = 0
    unveraendert_betreiberangaben: int = 0
    entfernt_datenbezuege: int = 0
    entfernt_restaurants: int = 0
    moegliche_dubletten: int = 0
    uebersprungen_ohne_lage: int = 0
    stand: str | None = None
    dauer_lesen_s: float = 0.0
    dauer_schreiben_s: float = 0.0
    trockenlauf: bool = False

    def als_text(self):
        werte = [
            ("Gelesen", self.gelesen),
            ("Neu", self.neu),
            ("Aktualisiert", self.aktualisiert),
            ("Unverändert", self.unveraendert),
            ("Unverändert (Betreiberangaben)", self.unveraendert_betreiberangaben),
            ("Entfernt (Datenbezüge)", self.entfernt_datenbezuege),
            ("Entfernt (Restaurants)", self.entfernt_restaurants),
            ("Mögliche Dubletten markiert", self.moegliche_dubletten),
            ("Übersprungen (ohne Lage)", self.uebersprungen_ohne_lage),
            ("Datenstand der Datei", self.stand or "unbekannt"),
            ("Dauer Lesen / Schreiben", f"{self.dauer_lesen_s:.2f} s / {self.dauer_schreiben_s:.2f} s"),
        ]
        zeilen = [f"{name + ':':<32}{wert}" for name, wert in werte]
        if self.trockenlauf:
            zeilen.append("TROCKENLAUF: alle Änderungen wurden zurückgerollt.")
        return "\n".join(zeilen)


def _einfuegen(model, objekte):
    """bulk_create in Batches (eigene Funktion, damit Tests einen Fehler mitten im Schreiben simulieren können)."""
    erzeugt = []
    for i in range(0, len(objekte), BATCH):
        erzeugt.extend(model.objects.bulk_create(objekte[i:i + BATCH]))
    return erzeugt


def quelle_holen(bezeichnung, speicherdauer_tage):
    """Quelle anlegen, falls sie fehlt; inaktive Quelle → Abbruch."""
    quelle, angelegt = ExterneDatenquelle.objects.get_or_create(
        bezeichnung=bezeichnung,
        defaults={"rang": RANG_OSM if bezeichnung == QUELLE_OSM else _freier_rang(),
                  "aktiv": True, "erlaubte_speicherdauer": timedelta(days=speicherdauer_tage)},
    )
    if not quelle.aktiv:
        raise Abbruch(f"Die Quelle „{bezeichnung}“ ist inaktiv. Nur aktive Quellen werden abgerufen; nichts geändert.")
    return quelle


def _freier_rang():
    hoechster = ExterneDatenquelle.objects.order_by("-rang").values_list("rang", flat=True).first() or 0
    return hoechster + 1


def _hat_bestaetigte_inhaberschaft():
    return Exists(Inhaberschaft.objects.filter(restaurant=OuterRef("pk"), status=Pruefstatus.BESTAETIGT))


def _osm_werte(o):
    return {
        "name": o.name, "lage": Point(o.lon, o.lat, srid=4326), "strasse": o.strasse, "hausnummer": o.hausnummer,
        "postleitzahl": o.postleitzahl, "ort": o.ort, "kuechen": o.kuechen, "angebot": o.angebot,
    }


def _gleich(feld, alt, neu):
    if feld == "lage":
        # ca. 1 cm Toleranz gegen Rundungsunterschiede
        return alt is not None and abs(alt.x - neu.x) < 1e-7 and abs(alt.y - neu.y) < 1e-7
    return alt == neu


def _dubletten_markieren(restaurant_ids):
    """Markiert Paare (älteres a, jüngeres b) innerhalb 50 m mit gleichem normalisiertem Namen, sofern a oder b
    neu/geändert ist: b.moegliche_dublette_von = a. Bereits gesetzte Markierungen bleiben bestehen."""
    if not restaurant_ids:
        return 0
    norm = (
        "regexp_replace(translate(replace(replace(replace(replace(lower({0}), 'ä', 'ae'), 'ö', 'oe'), "
        "'ü', 'ue'), 'ß', 'ss'), 'áàâãåéèêëíìîïóòôõúùûçñ', 'aaaaaeeeeiiiioooouuucn'), '[^a-z0-9]', '', 'g')"
    )
    sql = f"""
        WITH kandidaten AS (SELECT unnest(%s::bigint[]) AS id),
        paare AS (
            SELECT b.id AS jung, min(a.id) AS alt
            FROM bestand_restaurant a
            JOIN bestand_restaurant b ON a.id < b.id
                 AND ST_DWithin(a.lage, b.lage, %s)
                 AND {norm.format('a.name')} = {norm.format('b.name')}
            WHERE (a.id IN (SELECT id FROM kandidaten) OR b.id IN (SELECT id FROM kandidaten))
            GROUP BY b.id
        )
        UPDATE bestand_restaurant r SET moegliche_dublette_von_id = paare.alt
        FROM paare
        WHERE r.id = paare.jung AND r.moegliche_dublette_von_id IS NULL
    """
    with connection.cursor() as cursor:
        cursor.execute(sql, [list(restaurant_ids), DUBLETTEN_ABSTAND_M])
        return cursor.rowcount


def uebernahmelauf(datei, quelle_bezeichnung=QUELLE_OSM, bbox=None, speicherdauer_tage=30, trockenlauf=False):
    """SF-04: Datei lesen (Phase 1), dann in einer Transaktion abgleichen (Phase 2)."""
    z = Zusammenfassung(trockenlauf=trockenlauf)

    # Quelle vorab prüfen, damit eine inaktive Quelle auch vor dem Lesen abbricht
    if ExterneDatenquelle.objects.filter(bezeichnung=quelle_bezeichnung, aktiv=False).exists():
        raise Abbruch(f"Die Quelle „{quelle_bezeichnung}“ ist inaktiv. Nur aktive Quellen werden abgerufen; "
                      "nichts geändert.")

    # ---- Phase 1: komplett lesen (kein Schreibzugriff)
    beginn = time.perf_counter()
    gelesen = datei_lesen(datei, bbox)
    z.dauer_lesen_s = time.perf_counter() - beginn
    z.gelesen, z.uebersprungen_ohne_lage, z.stand = len(gelesen.restaurants), gelesen.uebersprungen_ohne_lage, gelesen.stand
    # gleiche Kennung doppelt in der Datei wäre ein Formatfehler
    nach_kennung = {o.externe_kennung: o for o in gelesen.restaurants}

    # ---- Phase 2: alles in einer Transaktion
    beginn = time.perf_counter()
    try:
        with transaction.atomic():
            quelle = quelle_holen(quelle_bezeichnung, speicherdauer_tage)
            jetzt = timezone.now()
            vorhandene = {
                b.externe_kennung: b
                for b in Datenbezug.objects.filter(quelle=quelle).select_related("restaurant").annotate(
                    geschuetzt=Exists(Inhaberschaft.objects.filter(
                        restaurant=OuterRef("restaurant"), status=Pruefstatus.BESTAETIGT))
                )
            }

            # aktualisieren
            geaenderte_restaurants, geaenderte_felder, bezuege = [], set(), []
            for kennung, o in nach_kennung.items():
                bezug = vorhandene.get(kennung)
                if bezug is None:
                    continue
                r, werte = bezug.restaurant, _osm_werte(o)
                felder = [f for f in OSM_FELDER if not (bezug.geschuetzt and f in BETREIBERFELDER)]
                geaendert = [f for f in felder if not _gleich(f, getattr(r, f), werte[f])]
                if geaendert:
                    for f in geaendert:
                        setattr(r, f, werte[f])
                    geaenderte_restaurants.append(r)
                    geaenderte_felder.update(geaendert)
                    z.aktualisiert += 1
                elif bezug.geschuetzt and any(not _gleich(f, getattr(r, f), werte[f]) for f in BETREIBERFELDER
                                              if f in werte):
                    z.unveraendert_betreiberangaben += 1
                else:
                    z.unveraendert += 1
                bezug.abgerufen_am = jetzt
                bezuege.append(bezug)
            if geaenderte_restaurants:
                Restaurant.objects.bulk_update(geaenderte_restaurants, sorted(geaenderte_felder), batch_size=BATCH)
            Datenbezug.objects.bulk_update(bezuege, ["abgerufen_am"], batch_size=BATCH)

            # neu anlegen: Restaurant + leere Speisekarte + Datenbezug
            neue = [o for k, o in nach_kennung.items() if k not in vorhandene]
            neue_restaurants = _einfuegen(Restaurant, [Restaurant(**_osm_werte(o)) for o in neue])
            _einfuegen(Speisekarte, [Speisekarte(restaurant=r, verweis=o.website)
                                     for r, o in zip(neue_restaurants, neue)])
            _einfuegen(Datenbezug, [Datenbezug(restaurant=r, quelle=quelle, externe_kennung=o.externe_kennung,
                                               abgerufen_am=jetzt) for r, o in zip(neue_restaurants, neue)])
            z.neu = len(neue_restaurants)

            # entfernen: Datenbezüge dieser Quelle (innerhalb der bbox), deren Objekt fehlt
            fehlend = Datenbezug.objects.filter(quelle=quelle).exclude(externe_kennung__in=list(nach_kennung))
            if bbox is not None:
                fehlend = fehlend.filter(restaurant__lage__intersects=bbox.als_polygon())
            betroffene = list(fehlend.values_list("restaurant_id", flat=True))
            z.entfernt_datenbezuege, _ = fehlend.delete()
            # Restaurant löschen, wenn kein Datenbezug und keine bestätigte Inhaberschaft mehr
            verwaist = (Restaurant.objects.filter(pk__in=betroffene)
                        .annotate(bezuege=Count("datenbezuege")).filter(bezuege=0)
                        .exclude(_hat_bestaetigte_inhaberschaft()))
            z.entfernt_restaurants = verwaist.count()
            verwaist.delete()

            # Dubletten für neue und geänderte Restaurants (in derselben Transaktion)
            z.moegliche_dubletten = _dubletten_markieren(
                [r.pk for r in neue_restaurants] + [r.pk for r in geaenderte_restaurants]
            )
            z.dauer_schreiben_s = time.perf_counter() - beginn
            if trockenlauf:
                raise _Trockenlauf
    except _Trockenlauf:
        pass
    return z
