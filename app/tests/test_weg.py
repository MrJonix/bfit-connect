"""P2 Weg (SF-08). GraphHopper wird nie echt aufgerufen: urlopen wird ersetzt."""
import copy
import io
import json
import math
import time
import urllib.error
from urllib.parse import parse_qs, urlparse

import pytest
from django.contrib.gis.geos import Point

from bestand.models import Fortbewegungsart, Restaurant
from weg import graphhopper
from weg.graphhopper import GraphHopperAdapter
from weg.logik import HINWEIS_NICHT_ERREICHBAR, HINWEIS_NICHT_ROUTBAR, weganfrage_beantworten
from weg.luftlinie import LuftlinienErsatz, haversine_m
from weg.routenberechnung import Koordinate, PunktNichtRoutbar

BAHNHOF = Koordinate(47.6586, 9.1772)
UNIVERSITAET = Koordinate(47.6894, 9.1866)

GH_ANTWORT = {
    "paths": [{
        "distance": 4030.5,
        "time": 2_904_000,  # ms → 48,4 min
        "points": {"type": "LineString",
                   "coordinates": [[9.1772, 47.6586], [9.1800, 47.6700], [9.1866, 47.6894]]},
        "snapped_waypoints": {"type": "LineString",
                              "coordinates": [[9.1772, 47.6586], [9.1866, 47.6894]]},
    }]
}


def antwort_mit_einrastpunkt(index, meter_nach_norden):
    """GH-Antwort, bei der Start (0) oder Ziel (-1) um `meter_nach_norden` versetzt eingerastet ist."""
    daten = copy.deepcopy(GH_ANTWORT)
    punkt = daten["paths"][0]["snapped_waypoints"]["coordinates"][index]
    punkt[1] += math.degrees(meter_nach_norden / 6_371_008.8)
    return daten


class Antwort(io.BytesIO):
    """Minimaler Ersatz für die Antwort von urlopen."""

    def __init__(self, daten, status=200):
        super().__init__(json.dumps(daten).encode())
        self.status = status


@pytest.fixture
def aufrufe(monkeypatch):
    """Ersetzt urlopen; Verhalten pro Test über aufrufe['verhalten'] steuerbar."""
    protokoll = {"urls": [], "verhalten": lambda url: Antwort(GH_ANTWORT)}

    def falsches_urlopen(url, timeout=None):
        protokoll["urls"].append(url)
        return protokoll["verhalten"](url)

    monkeypatch.setattr(graphhopper.urllib.request, "urlopen", falsches_urlopen)
    return protokoll


def http_fehler(code, daten=None):
    def verhalten(url):
        raise urllib.error.HTTPError(url, code, "Fehler", {}, io.BytesIO(json.dumps(daten or {}).encode()))
    return verhalten


@pytest.fixture
def restaurant(db):
    return Restaurant.objects.create(name="Mensa", lage=Point(UNIVERSITAET.lon, UNIVERSITAET.lat, srid=4326))


def adapter():
    return GraphHopperAdapter("http://graphhopper:8989")


# --------------------------------------------------------------------------- Adapter

def test_erfolg_wird_in_wegergebnis_umgesetzt(aufrufe):
    ergebnis = adapter().weg_berechnen(BAHNHOF, UNIVERSITAET, Fortbewegungsart.ZU_FUSS)
    assert ergebnis.quelle == "graphhopper"
    assert ergebnis.entfernung_m == 4030.5
    assert ergebnis.dauer_min == pytest.approx(48.4)
    assert ergebnis.wegpunkte[0] == Koordinate(47.6586, 9.1772)   # lat/lon aus [lon, lat]
    assert ergebnis.wegpunkte[-1] == Koordinate(47.6894, 9.1866)
    assert len(ergebnis.wegpunkte) == 3


@pytest.mark.parametrize("art, profil", [
    (Fortbewegungsart.ZU_FUSS, "foot"),
    (Fortbewegungsart.MIT_FAHRZEUG, "car"),
])
def test_profil_je_fortbewegungsart(aufrufe, art, profil):
    adapter().weg_berechnen(BAHNHOF, UNIVERSITAET, art)
    parameter = parse_qs(urlparse(aufrufe["urls"][0]).query)
    assert parameter["profile"] == [profil]
    assert parameter["point"] == ["47.6586,9.1772", "47.6894,9.1866"]
    assert parameter["points_encoded"] == ["false"]
    assert parameter["instructions"] == ["false"]
    assert parameter["locale"] == ["de"]


# --------------------------------------------------------------------------- Ausfälle → Luftlinie

@pytest.mark.django_db
def test_timeout_liefert_luftlinie_in_unter_1_s(aufrufe, restaurant):
    def haengt(url):
        time.sleep(2.5)
        return Antwort(GH_ANTWORT)
    aufrufe["verhalten"] = haengt

    beginn = time.perf_counter()
    weg = weganfrage_beantworten(BAHNHOF, restaurant, Fortbewegungsart.ZU_FUSS, routenberechnung=adapter())
    dauer = time.perf_counter() - beginn

    assert weg.quelle == "luftlinie"
    assert weg.hinweis == HINWEIS_NICHT_ERREICHBAR
    assert graphhopper.DEADLINE_S - 0.05 < dauer < 1.0


@pytest.mark.django_db
@pytest.mark.parametrize("verhalten", [
    pytest.param(lambda url: (_ for _ in ()).throw(urllib.error.URLError(ConnectionRefusedError(111, "refused"))),
                 id="verbindung_abgelehnt"),
    pytest.param(lambda url: (_ for _ in ()).throw(urllib.error.URLError("Name or service not known")),
                 id="dns_fehler"),
    pytest.param(http_fehler(500), id="http_500"),
    pytest.param(http_fehler(503), id="http_503"),
])
def test_nicht_erreichbar_liefert_luftlinie(aufrufe, restaurant, verhalten):
    aufrufe["verhalten"] = verhalten
    weg = weganfrage_beantworten(BAHNHOF, restaurant, routenberechnung=adapter())
    assert weg.quelle == "luftlinie"
    assert weg.hinweis == HINWEIS_NICHT_ERREICHBAR
    assert len(weg.wegpunkte) == 2


@pytest.mark.django_db
def test_http_400_liefert_luftlinie_mit_hinweis_nicht_routbar(aufrufe, restaurant):
    aufrufe["verhalten"] = http_fehler(400, {"message": "Point 0 is out of bounds"})
    weg = weganfrage_beantworten(BAHNHOF, restaurant, routenberechnung=adapter())
    assert weg.quelle == "luftlinie"
    assert weg.hinweis == HINWEIS_NICHT_ROUTBAR


@pytest.mark.django_db
def test_erfolg_ueber_ablauf(aufrufe, restaurant):
    weg = weganfrage_beantworten(BAHNHOF, restaurant, Fortbewegungsart.MIT_FAHRZEUG, routenberechnung=adapter())
    assert weg.quelle == "graphhopper" and weg.hinweis is None
    assert weg.start == weg.wegpunkte[0]
    assert weg.ziel == restaurant
    assert weg.fortbewegungsart == "mit_fahrzeug"


# --------------------------------------------------------------------------- Einrasten

@pytest.mark.django_db
@pytest.mark.parametrize("index", [0, -1], ids=["start", "ziel"])
def test_weit_eingerastet_liefert_luftlinie_nicht_routbar(aufrufe, restaurant, index):
    aufrufe["verhalten"] = lambda url: Antwort(antwort_mit_einrastpunkt(index, 1500))  # z. B. Punkt im See
    weg = weganfrage_beantworten(BAHNHOF, restaurant, routenberechnung=adapter())
    assert weg.quelle == "luftlinie"
    assert weg.hinweis == HINWEIS_NICHT_ROUTBAR


@pytest.mark.parametrize("art, meter, routbar", [
    (Fortbewegungsart.ZU_FUSS, 150, True),
    (Fortbewegungsart.ZU_FUSS, 250, False),
    (Fortbewegungsart.MIT_FAHRZEUG, 250, True),   # Fahrzeug darf weiter weg einrasten (Fußgängerzonen)
    (Fortbewegungsart.MIT_FAHRZEUG, 350, False),
])
def test_einrastgrenze_je_fortbewegungsart(aufrufe, art, meter, routbar):
    aufrufe["verhalten"] = lambda url: Antwort(antwort_mit_einrastpunkt(-1, meter))
    if routbar:
        assert adapter().weg_berechnen(BAHNHOF, UNIVERSITAET, art).quelle == "graphhopper"
    else:
        with pytest.raises(PunktNichtRoutbar):
            adapter().weg_berechnen(BAHNHOF, UNIVERSITAET, art)


def test_ohne_einrastpunkte_keine_pruefung(aufrufe):
    daten = copy.deepcopy(GH_ANTWORT)
    del daten["paths"][0]["snapped_waypoints"]
    aufrufe["verhalten"] = lambda url: Antwort(daten)
    assert adapter().weg_berechnen(BAHNHOF, UNIVERSITAET, Fortbewegungsart.ZU_FUSS).quelle == "graphhopper"


# --------------------------------------------------------------------------- Luftlinie

def test_luftlinie_bahnhof_universitaet():
    assert haversine_m(BAHNHOF, UNIVERSITAET) == pytest.approx(3500, abs=200)


@pytest.mark.parametrize("art, kmh", [(Fortbewegungsart.ZU_FUSS, 4.5), (Fortbewegungsart.MIT_FAHRZEUG, 30.0)])
def test_luftlinie_dauer_und_wegpunkte(art, kmh):
    ergebnis = LuftlinienErsatz().weg_berechnen(BAHNHOF, UNIVERSITAET, art)
    assert ergebnis.wegpunkte == [BAHNHOF, UNIVERSITAET]
    assert ergebnis.dauer_min == pytest.approx(ergebnis.entfernung_m / 1000 / kmh * 60)


# --------------------------------------------------------------------------- Endpunkt

@pytest.mark.django_db
def test_endpunkt_json(client, aufrufe, restaurant):
    antwort = client.get("/api/weg", {"start_lat": BAHNHOF.lat, "start_lon": BAHNHOF.lon,
                                      "restaurant_id": restaurant.pk, "art": "mit_fahrzeug"})
    assert antwort.status_code == 200
    daten = antwort.json()
    assert daten["quelle"] == "graphhopper" and daten["hinweis"] is None
    assert daten["fortbewegungsart"] == "mit_fahrzeug"
    assert daten["entfernung_m"] == 4030.5 and daten["dauer_min"] == 48.4
    assert daten["wegpunkte"][0] == [47.6586, 9.1772]


@pytest.mark.django_db
def test_endpunkt_standard_zu_fuss(client, aufrufe, restaurant):
    daten = client.get("/api/weg", {"start_lat": 47.6586, "start_lon": 9.1772,
                                    "restaurant_id": restaurant.pk}).json()
    assert daten["fortbewegungsart"] == "zu_fuss"
    assert "profile=foot" in aufrufe["urls"][0]


@pytest.mark.django_db
def test_endpunkt_unbekanntes_restaurant_404(client, aufrufe):
    antwort = client.get("/api/weg", {"start_lat": 47.6586, "start_lon": 9.1772, "restaurant_id": 999999})
    assert antwort.status_code == 404
    assert antwort.json()["fehler"]


@pytest.mark.django_db
@pytest.mark.parametrize("parameter", [
    {"start_lon": "9.17", "restaurant_id": "1"},
    {"start_lat": "91", "start_lon": "9.17", "restaurant_id": "1"},
    {"start_lat": "47.6", "start_lon": "-181", "restaurant_id": "1"},
    {"start_lat": "abc", "start_lon": "9.17", "restaurant_id": "1"},
    {"start_lat": "47.6", "start_lon": "9.17", "restaurant_id": "x"},
    {"start_lat": "47.6", "start_lon": "9.17"},
    {"start_lat": "47.6", "start_lon": "9.17", "restaurant_id": "1", "art": "fliegen"},
])
def test_endpunkt_ungueltige_parameter_400(client, aufrufe, parameter):
    antwort = client.get("/api/weg", parameter)
    assert antwort.status_code == 400
    assert antwort.json()["fehler"]
