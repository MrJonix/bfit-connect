"""P1 Suche (SF-07) mit kleinen, von Hand angelegten Daten."""
import math
from datetime import datetime, time, timedelta
from decimal import Decimal

import pytest
from django.contrib.gis.geos import Point
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from bestand.models import Gericht, Oeffnungszeit, Restaurant, Speisekarte
from suche.logik import Filter, Suchanfrage, Suchfehler, suchanfrage_beantworten

ZENTRUM = (47.6603, 9.1758)  # lat, lon
URL = "/api/suche/"


def punkt_nach_norden(meter):
    """Punkt `meter` nördlich des Zentrums (WGS84-Meridianradius bei 47,66° N)."""
    a, e2 = 6_378_137.0, 6.69437999014e-3
    s2 = math.sin(math.radians(ZENTRUM[0])) ** 2
    meridianradius = a * (1 - e2) / (1 - e2 * s2) ** 1.5
    return Point(ZENTRUM[1], ZENTRUM[0] + math.degrees(meter / meridianradius), srid=4326)


def restaurant(name, meter=100, **felder):
    return Restaurant.objects.create(name=name, lage=punkt_nach_norden(meter), **felder)


def gericht(r, name, form="vegan", allergene=(), angegeben=True, alter_tage=0):
    karte = r.speisekarten.first() or Speisekarte.objects.create(restaurant=r)
    return Gericht.objects.create(
        speisekarte=karte, name=name, preis=Decimal("9.90"), ernaehrungsform=form,
        allergene=list(allergene), allergene_angegeben=angegeben,
        zuletzt_bestaetigt_am=timezone.localdate() - timedelta(days=alter_tage),
    )


def suche(umkreis=5000, **filter_):
    return suchanfrage_beantworten(
        Suchanfrage(lat=ZENTRUM[0], lon=ZENTRUM[1], umkreis=umkreis, filter=Filter(**filter_))
    )


def namen(treffer):
    return [t.restaurant.name for t in treffer]


def gerichtnamen(treffer):
    return {g.name for t in treffer for g in t.passende_gerichte}


# --------------------------------------------------------------------------- Umkreis

@pytest.mark.django_db
def test_umkreis_grenze_4_9_km_drin_5_1_km_draussen():
    restaurant("nah", 4900)
    restaurant("fern", 5100)
    assert namen(suche(umkreis=5000)) == ["nah"]


@pytest.mark.django_db
def test_leerer_filter_liefert_alle_im_umkreis():
    for i, m in enumerate([100, 800, 2500, 4000]):
        restaurant(f"r{i}", m, preisniveau=None if i else "teuer")
    restaurant("ausserhalb", 6000)
    assert sorted(namen(suche())) == ["r0", "r1", "r2", "r3"]


@pytest.mark.django_db
def test_sortierung_nach_entfernung():
    for name, m in [("c", 3000), ("a", 200), ("b", 1500)]:
        restaurant(name, m)
    treffer = suche()
    assert namen(treffer) == ["a", "b", "c"]
    entfernungen = [t.entfernung for t in treffer]
    assert entfernungen == sorted(entfernungen)
    assert entfernungen[0] == pytest.approx(200, abs=1)


# --------------------------------------------------------------------------- Restaurant-Filter

@pytest.mark.django_db
def test_restaurant_ohne_preisniveau_bleibt_bei_preisfilter():
    restaurant("guenstig", preisniveau="guenstig")
    restaurant("teuer", preisniveau="teuer")
    restaurant("unbekannt", preisniveau=None)
    assert sorted(namen(suche(preisniveaus=["guenstig"]))) == ["guenstig", "unbekannt"]


@pytest.mark.django_db
def test_kuechenfilter():
    restaurant("ital", kuechen=["italienisch"])
    restaurant("ital_jap", kuechen=["italienisch", "japanisch"])
    restaurant("dt", kuechen=["deutsch"])
    assert sorted(namen(suche(bevorzugte_kuechen=["italienisch"]))) == ["ital", "ital_jap"]
    assert sorted(namen(suche(abgelehnte_kuechen=["japanisch"]))) == ["dt", "ital"]


def test_gleiche_bevorzugte_und_abgelehnte_kueche_ist_fehler():
    with pytest.raises(Suchfehler):
        Filter(bevorzugte_kuechen=["italienisch"], abgelehnte_kuechen=["italienisch"])


# --------------------------------------------------------------------------- Gericht-Filter

@pytest.mark.django_db
def test_allergenfilter_milch():
    r = restaurant("lokal")
    gericht(r, "mit_milch", allergene=["milch"])
    gericht(r, "ohne_angabe", angegeben=False)
    gericht(r, "veraltet", alter_tage=181)
    gericht(r, "passt", allergene=["senf"])
    treffer = suche(ausgeschlossene_allergene=["milch"])
    assert gerichtnamen(treffer) == {"passt"}
    assert all(g.allergenangabe_aktuell for t in treffer for g in t.passende_gerichte)


@pytest.mark.django_db
def test_allergenfilter_ohne_passendes_gericht_kein_treffer():
    r = restaurant("nur_milch")
    gericht(r, "mit_milch", allergene=["milch"])
    gericht(r, "ohne_angabe", angegeben=False)
    assert suche(ausgeschlossene_allergene=["milch"]) == []


@pytest.mark.django_db
def test_ohne_allergenfilter_gericht_ohne_angabe_gekennzeichnet():
    r = restaurant("lokal")
    gericht(r, "ohne_angabe", angegeben=False)
    gericht(r, "veraltet", alter_tage=181)
    gericht(r, "aktuell")
    kennzeichnung = {g.name: g.allergenangabe_aktuell for g in suche()[0].passende_gerichte}
    assert kennzeichnung == {"ohne_angabe": False, "veraltet": False, "aktuell": True}


@pytest.mark.django_db
def test_vegetarisch_enthaelt_vegane_gerichte():
    r = restaurant("lokal")
    gericht(r, "vegan", form="vegan")
    gericht(r, "vegetarisch", form="vegetarisch")
    gericht(r, "omnivor", form="omnivor")
    assert gerichtnamen(suche(ernaehrungsform="vegetarisch")) == {"vegan", "vegetarisch"}
    assert gerichtnamen(suche(ernaehrungsform="vegan")) == {"vegan"}


@pytest.mark.django_db
def test_anzahl_vegane_gerichte_zaehlt_alle_veganen():
    r = restaurant("lokal")
    gericht(r, "v1", form="vegan", allergene=["milch"])
    gericht(r, "v2", form="vegan")
    gericht(r, "o", form="omnivor")
    treffer = suche(ausgeschlossene_allergene=["milch"])
    assert treffer[0].restaurant.anzahl_vegane_gerichte == 2
    assert gerichtnamen(treffer) == {"v2", "o"}


# --------------------------------------------------------------------------- Öffnungszeiten

@pytest.mark.django_db
def test_nur_geoeffnete_inkl_ueber_mitternacht():
    tag = restaurant("tagsueber")
    Oeffnungszeit.objects.create(restaurant=tag, tag="montag", von=time(11), bis=time(22))
    nacht = restaurant("nachts")
    Oeffnungszeit.objects.create(restaurant=nacht, tag="montag", von=time(18), bis=time(2))

    def offen(zeitpunkt):
        anfrage = Suchanfrage(lat=ZENTRUM[0], lon=ZENTRUM[1], umkreis=5000, zeitpunkt=zeitpunkt,
                              filter=Filter(nur_geoeffnete=True))
        return sorted(namen(suchanfrage_beantworten(anfrage)))

    # 2026-12-14 ist ein Montag
    assert offen(datetime(2026, 12, 14, 12, 0)) == ["tagsueber"]
    assert offen(datetime(2026, 12, 14, 21, 0)) == ["nachts", "tagsueber"]
    assert offen(datetime(2026, 12, 15, 1, 30)) == ["nachts"]   # Dienstag, Folgetag
    assert offen(datetime(2026, 12, 15, 12, 0)) == []


# --------------------------------------------------------------------------- Abfragen / HTTP

@pytest.mark.django_db
def test_hoechstens_3_sql_abfragen():
    for i in range(5):
        r = restaurant(f"r{i}", 100 + i * 100)
        for j in range(4):
            gericht(r, f"g{i}{j}", form=["vegan", "omnivor"][j % 2])
    with CaptureQueriesContext(connection) as abfragen:
        treffer = suche(ernaehrungsform="vegan", ausgeschlossene_allergene=["milch"])
        _ = [(t.restaurant.anzahl_vegane_gerichte, len(t.passende_gerichte)) for t in treffer]
    assert len(treffer) == 5
    assert len(abfragen) <= 3


@pytest.mark.django_db
def test_endpunkt_liefert_json(client):
    r = restaurant("lokal", preisniveau="mittel", kuechen=["deutsch"])
    gericht(r, "ohne_angabe", angegeben=False)
    antwort = client.get(URL, {"lat": ZENTRUM[0], "lon": ZENTRUM[1], "umkreis": 500})
    assert antwort.status_code == 200
    daten = antwort.json()
    assert daten["anzahl"] == 1
    t = daten["treffer"][0]
    assert set(t) == {"id", "name", "entfernung_m", "lage", "preisniveau", "kuechen",
                      "anzahl_vegane_gerichte", "passende_gerichte"}
    assert t["passende_gerichte"][0]["allergenangabe_aktuell"] is False
    assert set(t["passende_gerichte"][0]) == {"id", "name", "preis", "ernaehrungsform", "allergene",
                                              "allergenangabe_aktuell"}


@pytest.mark.django_db
def test_endpunkt_mehrfachparameter(client):
    restaurant("g", preisniveau="guenstig")
    restaurant("t", preisniveau="teuer")
    restaurant("s", preisniveau="sehr_teuer")
    basis = {"lat": ZENTRUM[0], "lon": ZENTRUM[1]}
    a = client.get(URL, {**basis, "preisniveau": ["guenstig", "teuer"]}).json()
    b = client.get(URL, {**basis, "preisniveau": "guenstig,teuer"}).json()
    assert a["anzahl"] == b["anzahl"] == 2


@pytest.mark.django_db
@pytest.mark.parametrize("parameter", [
    {"lat": "47.66", "lon": "9.17", "kueche": "italienisch", "ohne_kueche": "italienisch"},
    {"lat": "47.66", "lon": "9.17", "umkreis": "5001"},
    {"lat": "47.66", "lon": "9.17", "umkreis": "0"},
    {"lat": "47.66", "lon": "9.17", "ohne_allergene": "kaese"},
    {"lat": "91", "lon": "9.17"},
    {"lat": "47.66", "lon": "181"},
    {"lon": "9.17"},
    {"lat": "abc", "lon": "9.17"},
    {"lat": "47.66", "lon": "9.17", "ernaehrungsform": "vegan,vegetarisch"},
    {"lat": "47.66", "lon": "9.17", "nur_geoeffnete": "vielleicht"},
    {"lat": "47.66", "lon": "9.17", "zeitpunkt": "gestern"},
])
def test_ungueltige_parameter_400(client, parameter):
    antwort = client.get(URL, parameter)
    assert antwort.status_code == 400
    assert antwort.json()["fehler"]
