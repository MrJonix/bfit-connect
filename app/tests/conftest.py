"""Gemeinsame Fixtures für die Tests."""
from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.contrib.gis.geos import Point

from bestand.models import ExterneDatenquelle, Restaurant, Restaurantbetreiber


@pytest.fixture
def restaurant(db):
    return Restaurant.objects.create(name="Testlokal", lage=Point(9.1758, 47.6603, srid=4326))


@pytest.fixture
def betreiber_factory(db):
    def erzeugen(name):
        user = get_user_model().objects.create_user(username=name, password="test-passwort-123")
        return Restaurantbetreiber.objects.create(user=user, name=name, kontakt=f"{name}@example.org")

    return erzeugen


@pytest.fixture
def quelle(db):
    return ExterneDatenquelle.objects.create(
        bezeichnung="Testquelle", rang=1, erlaubte_speicherdauer=timedelta(days=30)
    )
