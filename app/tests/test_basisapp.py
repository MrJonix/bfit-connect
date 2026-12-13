"""Simulation der Basis-App: Seite lädt und enthält die Auswahlwerte der Schnittstellen."""
import pytest
from django.urls import reverse

from bestand.models import Allergen, Kueche


@pytest.mark.django_db
def test_seite_laedt_ohne_anmeldung(client):
    antwort = client.get(reverse("basisapp:start"))
    text = antwort.content.decode()
    assert antwort.status_code == 200
    assert 'max="5000"' in text  # Höchstwert der Suche (P1)
    assert all(f'value="{a}"' in text for a in Allergen.values)
    assert all(f'value="{k}"' in text for k in Kueche.values)
    assert "basisapp/basisapp.js" in text


def test_skript_ruft_beide_schnittstellen_auf():
    from django.contrib.staticfiles import finders
    skript = open(finders.find("basisapp/basisapp.js"), encoding="utf-8").read()
    assert '"/api/suche"' in skript and '"/api/weg"' in skript
    assert "innerHTML" not in skript  # Antworttexte nur über textContent einsetzen
