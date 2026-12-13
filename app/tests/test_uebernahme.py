"""P3 Übernahmelauf (SF-04) mit kleinen, handgeschriebenen OSM-Dateien."""
import re
from io import StringIO
from pathlib import Path
from unittest import mock

import osmium
import pytest
from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command

from bestand.models import Datenbezug, ExterneDatenquelle, Inhaberschaft, Restaurant, Restaurantbetreiber
from uebernahme import abgleich

DATEN = Path(__file__).parent / "daten"
GUELTIG = DATEN / "gueltig.osm"
GUELTIG_V2 = DATEN / "gueltig_v2.osm"
FEHLERHAFT = DATEN / "fehlerhaft.osm"


def lauf(datei, *argumente):
    ausgabe = StringIO()
    call_command("uebernahme", "--datei", str(datei), *argumente, stdout=ausgabe)
    return ausgabe.getvalue()


def osm(kennung):
    return Datenbezug.objects.get(quelle__bezeichnung="OpenStreetMap", externe_kennung=kennung).restaurant


def bestand():
    """Schnappschuss des Bestands für den Vergleich vorher/nachher."""
    return (
        sorted(Restaurant.objects.values_list("id", "name", "moegliche_dublette_von_id")),
        sorted(Datenbezug.objects.values_list("id", "externe_kennung", "abgerufen_am")),
    )


@pytest.fixture
def pbf_dateien(tmp_path):
    """Gültige .pbf aus gueltig.osm (pyosmium SimpleWriter) und eine abgeschnittene Kopie."""
    gueltig = tmp_path / "gueltig.osm.pbf"
    with osmium.SimpleWriter(str(gueltig)) as schreiber:
        for objekt in osmium.FileProcessor(str(GUELTIG)):
            schreiber.add(objekt)
    daten = gueltig.read_bytes()
    abgeschnitten = tmp_path / "abgeschnitten.osm.pbf"
    abgeschnitten.write_bytes(daten[: len(daten) // 2])
    return gueltig, abgeschnitten


# --------------------------------------------------------------------------- erster Lauf

@pytest.mark.django_db
def test_erster_lauf_anzahl_und_abbildung():
    ausgabe = lauf(GUELTIG)
    assert Restaurant.objects.count() == 4  # Bank und namenloses Restaurant werden ignoriert
    assert Datenbezug.objects.filter(quelle__bezeichnung="OpenStreetMap").count() == 4
    quelle = ExterneDatenquelle.objects.get(bezeichnung="OpenStreetMap")
    assert quelle.rang == 1 and quelle.aktiv
    assert "Neu:" in ausgabe

    roma = osm("node/101")
    assert roma.kuechen == ["italienisch"]  # italian;pizza
    assert roma.angebot == ["vegetarisch"]
    assert (roma.strasse, roma.hausnummer, roma.postleitzahl, roma.ort) == ("Marktstätte", "5", "78462", "Konstanz")
    assert roma.speisekarten.get().verweis == "https://pizzeria-roma.example"
    assert osm("node/102").kuechen == ["tuerkisch", "amerikanisch"]  # kebab;burger
    cafe = osm("node/103")
    assert cafe.kuechen == ["sonstige"] and cafe.angebot == ["vegan"]
    assert osm("way/301").kuechen == ["japanisch", "thailaendisch"]


@pytest.mark.django_db
def test_way_hat_schwerpunkt():
    lauf(GUELTIG)
    lage = osm("way/301").lage
    assert lage.x == pytest.approx(9.179067, abs=1e-6)
    assert lage.y == pytest.approx(47.66200, abs=1e-6)


@pytest.mark.django_db
def test_dublette_30m_markiert_80m_nicht():
    lauf(GUELTIG)
    roma_a, roma_b = osm("node/101"), osm("node/102")
    assert roma_b.moegliche_dublette_von == roma_a  # „PIZZERIA ROMA!“ normalisiert gleich, älteres Restaurant
    assert roma_a.moegliche_dublette_von is None
    assert osm("node/103").moegliche_dublette_von is None
    assert osm("way/301").moegliche_dublette_von is None


@pytest.mark.django_db
def test_pbf_wird_gelesen(pbf_dateien):
    gueltig, _ = pbf_dateien
    lauf(gueltig)
    assert Restaurant.objects.count() == 4


# --------------------------------------------------------------------------- weitere Läufe

@pytest.mark.django_db
def test_zweiter_lauf_ist_idempotent():
    lauf(GUELTIG)
    ids = sorted(Restaurant.objects.values_list("id", flat=True))
    ausgabe = lauf(GUELTIG)
    assert sorted(Restaurant.objects.values_list("id", flat=True)) == ids
    assert re.search(r"^Neu:\s+0$", ausgabe, re.M)
    assert re.search(r"^Unverändert:\s+4$", ausgabe, re.M)
    assert Datenbezug.objects.count() == 4


@pytest.mark.django_db
def test_v2_entfernt_fehlendes_und_aktualisiert_umbenanntes():
    lauf(GUELTIG)
    weg_id = osm("node/103").pk
    lauf(GUELTIG_V2)
    assert not Restaurant.objects.filter(pk=weg_id).exists()
    assert not Datenbezug.objects.filter(externe_kennung="node/103").exists()
    assert osm("way/301").name == "Café Mondial am See"
    assert Restaurant.objects.count() == 3


@pytest.mark.django_db
def test_bestaetigte_inhaberschaft_schuetzt_betreiberangaben():
    lauf(GUELTIG)
    cafe = osm("node/103")
    cafe.name, cafe.kuechen = "Mondial (vom Betreiber)", ["franzoesisch"]
    cafe.save()
    betreiber = Restaurantbetreiber.objects.create(
        user=get_user_model().objects.create_user("betreiber"), name="B", kontakt="b@example.org")
    inhaberschaft = Inhaberschaft.objects.create(restaurant=cafe, betreiber=betreiber)
    inhaberschaft.bestaetigen()
    inhaberschaft.save()

    lauf(GUELTIG)  # OSM hat weiterhin „Café Mondial“
    cafe.refresh_from_db()
    assert cafe.name == "Mondial (vom Betreiber)" and cafe.kuechen == ["franzoesisch"]

    lauf(GUELTIG_V2)  # Objekt fehlt in OSM → Datenbezug weg, Restaurant bleibt
    assert Restaurant.objects.filter(pk=cafe.pk).exists()
    assert not cafe.datenbezuege.exists()


@pytest.mark.django_db
def test_testdaten_bleiben_unangetastet():
    call_command("testdaten_erzeugen", "--restaurants", "3", "--gerichte", "2", "--seed", "1", stdout=StringIO())
    vorher = sorted(Restaurant.objects.filter(datenbezuege__quelle__bezeichnung="Testdaten")
                    .values_list("id", "name", "moegliche_dublette_von_id"))
    lauf(GUELTIG)
    lauf(GUELTIG_V2)
    nachher = sorted(Restaurant.objects.filter(datenbezuege__quelle__bezeichnung="Testdaten")
                     .values_list("id", "name", "moegliche_dublette_von_id"))
    assert vorher == nachher


@pytest.mark.django_db
def test_trockenlauf_aendert_nichts():
    ausgabe = lauf(GUELTIG, "--trockenlauf")
    assert "TROCKENLAUF" in ausgabe
    assert Restaurant.objects.count() == 0


# --------------------------------------------------------------------------- Bestand bleibt unverändert

@pytest.mark.django_db
@pytest.mark.parametrize("datei", ["osm", "pbf"])
def test_fehlerhafte_datei_bestand_unveraendert(pbf_dateien, datei):
    lauf(GUELTIG)
    vorher = bestand()
    kaputt = FEHLERHAFT if datei == "osm" else pbf_dateien[1]
    with pytest.raises(CommandError, match="Bestand unverändert"):
        lauf(kaputt)
    assert bestand() == vorher


@pytest.mark.django_db
def test_nicht_vorhandene_datei():
    with pytest.raises(CommandError, match="nicht gefunden"):
        lauf(DATEN / "gibt_es_nicht.osm")
    assert Restaurant.objects.count() == 0


@pytest.mark.django_db
def test_fehler_mitten_im_schreiben_rollback(tmp_path):
    lauf(GUELTIG)
    vorher = bestand()
    echtes_einfuegen = abgleich._einfuegen
    aufrufe = {"n": 0}

    def einfuegen_mit_fehler(model, objekte):
        aufrufe["n"] += 1
        if aufrufe["n"] == 2:  # Restaurants sind schon geschrieben, dann bricht es ab
            raise RuntimeError("simulierter Datenbankfehler")
        return echtes_einfuegen(model, objekte)

    v3 = GUELTIG_V2.read_text().replace('<node id="102"', '<node id="999" version="1" lat="47.665" lon="9.17">'
                                        '<tag k="amenity" v="cafe"/><tag k="name" v="Neu"/></node>\n  <node id="102"')
    datei = tmp_path / "v3.osm"
    datei.write_text(v3)
    with mock.patch.object(abgleich, "_einfuegen", einfuegen_mit_fehler):
        with pytest.raises(CommandError, match="Rollback"):
            lauf(datei)
    assert aufrufe["n"] == 2
    assert bestand() == vorher


@pytest.mark.django_db
def test_inaktive_quelle_bricht_ab():
    from datetime import timedelta
    ExterneDatenquelle.objects.create(bezeichnung="OpenStreetMap", rang=1, aktiv=False,
                                      erlaubte_speicherdauer=timedelta(days=30))
    with pytest.raises(CommandError, match="inaktiv"):
        lauf(GUELTIG)
    assert Restaurant.objects.count() == 0
    assert Datenbezug.objects.count() == 0
