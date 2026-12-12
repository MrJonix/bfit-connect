"""Health-Endpunkt (GraphHopper wird gemockt, damit der Test unabhängig vom Dienst ist)."""
from unittest import mock

import pytest


@pytest.mark.django_db
def test_health_ok(client):
    with mock.patch("bestand.views._graphhopper_pruefen", return_value="ok"):
        antwort = client.get("/api/health")
    assert antwort.status_code == 200
    daten = antwort.json()
    assert daten["db"] == "ok" and daten["graphhopper"] == "ok"
    assert daten["postgis_version"]


@pytest.mark.django_db
def test_health_503_wenn_graphhopper_fehlt(client, settings):
    settings.GRAPHHOPPER_URL = "http://127.0.0.1:9"  # nichts lauscht dort
    antwort = client.get("/api/health")
    assert antwort.status_code == 503
    assert antwort.json()["graphhopper"] == "fehler"
