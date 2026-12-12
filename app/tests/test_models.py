"""Regeln des Fachklassenmodells."""
from datetime import timedelta
from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from bestand.models import (
    Datenbezug,
    Ernaehrungsform,
    Gericht,
    Inhaberschaft,
    Pruefstatus,
    Speisekarte,
)


# --------------------------------------------------------------------------- Inhaberschaft

@pytest.mark.django_db
def test_zwei_beantragte_inhaberschaften_erlaubt(restaurant, betreiber_factory):
    Inhaberschaft.objects.create(restaurant=restaurant, betreiber=betreiber_factory("a"))
    Inhaberschaft.objects.create(restaurant=restaurant, betreiber=betreiber_factory("b"))
    assert restaurant.inhaberschaften.filter(status=Pruefstatus.BEANTRAGT).count() == 2


@pytest.mark.django_db
def test_zweite_bestaetigte_inhaberschaft_verboten(restaurant, betreiber_factory):
    erste = Inhaberschaft.objects.create(restaurant=restaurant, betreiber=betreiber_factory("a"))
    erste.bestaetigen()
    erste.save()
    zweite = Inhaberschaft.objects.create(restaurant=restaurant, betreiber=betreiber_factory("b"))
    zweite.bestaetigen()
    with pytest.raises(IntegrityError), transaction.atomic():
        zweite.save()


@pytest.mark.django_db
def test_bestaetigen_und_ablehnen_setzen_status_und_datum(restaurant, betreiber_factory):
    antrag = Inhaberschaft(restaurant=restaurant, betreiber=betreiber_factory("a"))
    assert antrag.status == Pruefstatus.BEANTRAGT and antrag.geprueft_am is None
    antrag.ablehnen()
    assert antrag.status == Pruefstatus.ABGELEHNT
    assert antrag.geprueft_am == timezone.localdate()
    antrag.bestaetigen()
    assert antrag.status == Pruefstatus.BESTAETIGT


# --------------------------------------------------------------------------- Gericht

def _gericht(**felder):
    werte = {"name": "Testgericht", "preis": Decimal("9.50"), "ernaehrungsform": Ernaehrungsform.VEGAN}
    werte.update(felder)
    return Gericht(**werte)


def test_allergenangabe_nicht_angegeben():
    assert _gericht(allergene_angegeben=False).allergenangabe_aktuell is False


def test_allergenangabe_angegeben_und_frisch():
    assert _gericht(allergene_angegeben=True).allergenangabe_aktuell is True


def test_allergenangabe_angegeben_und_181_tage_alt():
    alt = timezone.localdate() - timedelta(days=181)
    gericht = _gericht(allergene_angegeben=True, zuletzt_bestaetigt_am=alt)
    assert gericht.allergenangabe_aktuell is False
    gericht.bestaetigen()
    assert gericht.allergenangabe_aktuell is True


@pytest.mark.django_db
def test_preis_muss_positiv_sein(restaurant):
    karte = Speisekarte.objects.create(restaurant=restaurant)
    with pytest.raises(IntegrityError), transaction.atomic():
        _gericht(speisekarte=karte, preis=Decimal("0.00")).save()


# --------------------------------------------------------------------------- Datenbezug

@pytest.mark.django_db
def test_datenbezug_vor_ablauf_nicht_veraltet(restaurant, quelle):
    bezug = Datenbezug(restaurant=restaurant, quelle=quelle, externe_kennung="x",
                       abgerufen_am=timezone.now() - timedelta(days=29))
    assert bezug.ist_veraltet() is False


@pytest.mark.django_db
def test_datenbezug_nach_ablauf_veraltet(restaurant, quelle):
    bezug = Datenbezug(restaurant=restaurant, quelle=quelle, externe_kennung="x",
                       abgerufen_am=timezone.now() - timedelta(days=31))
    assert bezug.ist_veraltet() is True
