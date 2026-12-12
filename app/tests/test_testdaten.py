"""Testdaten-Generator (P1)."""
from io import StringIO

import pytest
from django.core.management import call_command

from bestand.models import Datenbezug, Gericht, Restaurant, Speisekarte


def _erzeugen(seed, loeschen=True):
    argumente = ["--restaurants", "5", "--gerichte", "3", "--seed", str(seed)]
    if loeschen:
        argumente.append("--loeschen")
    call_command("testdaten_erzeugen", *argumente, stdout=StringIO())


def _schnappschuss():
    return [(r.name, round(r.lage.x, 9), round(r.lage.y, 9)) for r in Restaurant.objects.order_by("id")]


@pytest.mark.django_db
def test_generator_erzeugt_genaue_anzahlen():
    _erzeugen(42)
    assert Restaurant.objects.count() == 5
    assert Speisekarte.objects.count() == 5
    assert Gericht.objects.count() == 15
    assert Datenbezug.objects.filter(quelle__bezeichnung="Testdaten").count() == 5


@pytest.mark.django_db
def test_gleicher_seed_gleiche_namen_und_koordinaten():
    _erzeugen(42)
    erster = _schnappschuss()
    _erzeugen(42)  # --loeschen ersetzt den Bestand
    assert _schnappschuss() == erster
    assert Restaurant.objects.count() == 5


@pytest.mark.django_db
def test_anderer_seed_andere_daten():
    _erzeugen(42)
    erster = _schnappschuss()
    _erzeugen(7)
    assert _schnappschuss() != erster
