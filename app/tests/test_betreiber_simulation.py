"""Betreiber-Simulation: passende Speisekarten je Art, Öffnungszeiten, Löschen nur der simulierten Daten."""
import pytest
from django.contrib.auth import get_user_model
from django.contrib.gis.geos import Point
from django.core.management import call_command

from bestand.models import Speisekarte, Gericht, Inhaberschaft, Oeffnungszeit, Pruefstatus, Restaurant, Restaurantbetreiber
from betreiber import simulation_katalog as katalog


def restaurant(name, kuechen=(), lon=9.1750, lat=47.6640):
    return Restaurant.objects.create(name=name, lage=Point(lon, lat, srid=4326), kuechen=list(kuechen))


@pytest.mark.parametrize("name, kuechen, art", [
    ("Coffee Fellows", ["sonstige"], "cafe"),
    ("Rosgartencafé", ["deutsch"], "cafe"),
    ("Eiscafé Venezia", ["italienisch"], "eiscafe"),
    ("Miss Saigon", ["vietnamesisch"], "asia"),
    ("Asia Fast Food Imbiss", [], "asia"),
    ("Sushi-Bar Tatsumi", [], "sushi"),
    ("Pizzeria Mamma Mia", [], "italienisch"),
    ("Kebap Pizza House", [], "tuerkisch"),
    ("Phoenix Bar", [], "deutsch"),
    ("Eisenbahner Stube", [], "deutsch"),
])
def test_art_bestimmen(name, kuechen, art):
    assert katalog.art_bestimmen(kuechen, name) == art


def test_katalog_vollstaendig():
    for art, gerichte in katalog.GERICHTE.items():
        assert art in katalog.KUECHE_JE_ART and art in katalog.PREISNIVEAU_JE_ART
        for _, _, form, allergene, preis in gerichte:
            assert form in katalog.FORMEN and preis > 0
            assert all(k in katalog.ALLERGEN_KUERZEL for k in allergene.split(",") if k)


@pytest.mark.django_db
def test_simulation_und_loeschen():
    cafe = restaurant("Café am Markt")
    osm_karte = Speisekarte.objects.create(restaurant=restaurant("Pizzeria Napoli"), verweis="https://napoli.example")
    asia = restaurant("Asia Wok Haus")
    fern = restaurant("Gasthaus weit weg", lat=48.5)  # außerhalb des Umkreises
    vorhanden = restaurant("Pizzeria mit echtem Betreiber")
    echter = Restaurantbetreiber.objects.create(
        user=get_user_model().objects.create(username="echt@example.org"), name="Echt", kontakt="1")
    Inhaberschaft.objects.create(restaurant=vorhanden, betreiber=echter, status=Pruefstatus.BESTAETIGT)

    call_command("betreiber_simulieren", anzahl=10, anteil_offen=0)

    for r in (cafe, asia):
        r.refresh_from_db()
        assert r.inhaberschaften.get().status == Pruefstatus.BESTAETIGT
        assert r.betreiberangaben_stand and r.preisniveau and r.angebot
        assert r.oeffnungszeiten.exists()
    erlaubt = {"cafe": {g[0] for g in katalog.GERICHTE["cafe"]}, "asia": {g[0] for g in katalog.GERICHTE["asia"]}}
    cafe_gerichte = Gericht.objects.filter(speisekarte__restaurant=cafe)
    asia_gerichte = Gericht.objects.filter(speisekarte__restaurant=asia)
    assert cafe_gerichte.count() >= 6 and set(cafe_gerichte.values_list("name", flat=True)) <= erlaubt["cafe"]
    assert asia_gerichte.count() >= 6 and set(asia_gerichte.values_list("name", flat=True)) <= erlaubt["asia"]
    assert not Gericht.objects.filter(allergene_angegeben=False).exists()
    assert asia.kuechen == ["vietnamesisch"]  # ohne OSM-Küche: passende Küche ergänzt
    # vorhandene Speisekarte (aus OSM) wird weiterverwendet, wie im Portal
    assert osm_karte.restaurant.speisekarten.count() == 1 and osm_karte.gerichte.count() >= 6
    # nicht im Umkreis bzw. schon vergeben → unberührt
    assert not fern.inhaberschaften.exists()
    assert vorhanden.inhaberschaften.get().betreiber == echter

    # erneuter Lauf ersetzt die Simulation statt sie zu verdoppeln
    call_command("betreiber_simulieren", anzahl=10, anteil_offen=0)
    assert Restaurantbetreiber.objects.count() == 4

    call_command("betreiber_simulieren", loeschen=True)
    assert list(Restaurantbetreiber.objects.all()) == [echter]
    assert not Gericht.objects.exists() and not Oeffnungszeit.objects.exists()
    assert Speisekarte.objects.filter(pk=osm_karte.pk).exists()  # OSM-Karte bleibt
    cafe.refresh_from_db()
    assert cafe.betreiberangaben_stand is None and cafe.preisniveau is None
