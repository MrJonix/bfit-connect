"""P4: Betreiber- und Verwaltungsdialog (SF-01–03, SF-05, SF-06)."""
from datetime import timedelta
from decimal import Decimal

import pytest
from axes.models import AccessAttempt
from axes.utils import reset as axes_reset
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.gis.geos import Point
from django.core import mail
from django.urls import reverse
from django.utils import timezone

from bestand.models import (Gericht, Inhaberschaft, Oeffnungszeit, Pruefstatus, Restaurant, Restaurantbetreiber,
                            Speisekarte)

PASSWORT = "Seeufer-Pizza-2026!"


# --------------------------------------------------------------------------- Hilfen

@pytest.fixture
def lokal(db):
    return Restaurant.objects.create(name="Pizzeria Roma", ort="Konstanz", strasse="Marktstätte", hausnummer="5",
                                     lage=Point(9.175, 47.66, srid=4326))


@pytest.fixture
def admin_client(client, db):
    admin = get_user_model().objects.create_superuser("verwaltung", "verwaltung@example.org", "admin-pw-12345!")
    client.force_login(admin)  # Admin-Anmeldung selbst ist nicht Gegenstand dieser Tests
    return client


def registrieren(client, restaurant, email="wirt@example.org", name="Mario Rossi"):
    return client.post(reverse("betreiber:registrieren") + f"?suche={restaurant.name[:5]}", {
        "suche": restaurant.name[:5], "name": name, "kontakt": "07531 123456", "email": email,
        "passwort1": PASSWORT, "passwort2": PASSWORT, "restaurant": restaurant.pk,
    })


def anmelden(client, email="wirt@example.org", passwort=PASSWORT):
    return client.post(reverse("betreiber:anmelden"), {"username": email, "password": passwort})


def admin_aktion(admin_client, aktion, *inhaberschaften):
    return admin_client.post(reverse("admin:bestand_inhaberschaft_changelist"), {
        "action": aktion, "_selected_action": [i.pk for i in inhaberschaften]}, follow=True)


def bestaetigter_betreiber(name, restaurant):
    user = get_user_model().objects.create_user(username=f"{name}@example.org", email=f"{name}@example.org",
                                                password=PASSWORT)
    betreiber = Restaurantbetreiber.objects.create(user=user, name=name, kontakt="0")
    Inhaberschaft.objects.create(restaurant=restaurant, betreiber=betreiber, status=Pruefstatus.BESTAETIGT,
                                 geprueft_am=timezone.localdate())
    return user


def restaurant_daten(name="Pizzeria Roma am Markt", zeiten=(), vorhanden=0, **weitere):
    """POST-Daten der Seite Restaurantangaben inkl. Formset Öffnungszeiten (Präfix „zeiten“)."""
    daten = {"name": name, "strasse": "Marktstätte", "hausnummer": "5", "postleitzahl": "78462", "ort": "Konstanz",
             "land": "Deutschland", "kuechen": ["italienisch"], "preisniveau": "mittel", "angebot": ["vegetarisch"],
             "zeiten-TOTAL_FORMS": str(len(zeiten)), "zeiten-INITIAL_FORMS": str(vorhanden),
             "zeiten-MIN_NUM_FORMS": "0", "zeiten-MAX_NUM_FORMS": "1000"}
    for i, zeile in enumerate(zeiten):
        for feld, wert in zeile.items():
            daten[f"zeiten-{i}-{feld}"] = wert
    daten.update(weitere)
    return daten


def gericht_daten(**abweichend):
    daten = {"name": "Margherita", "beschreibung": "", "preis": "9.50", "ernaehrungsform": "vegetarisch",
             "allergene": ["glutenhaltiges_getreide", "milch"]}
    daten.update(abweichend)
    return daten


# --------------------------------------------------------------------------- kompletter Ablauf

def test_kompletter_ablauf(client, admin_client, lokal, django_user_model):
    betreiber_client = client.__class__()

    # 1. Registrierung → Inhaberschaft beantragt
    antwort = registrieren(betreiber_client, lokal)
    assert antwort.status_code == 302 and antwort.url == reverse("betreiber:registriert")
    assert "Wir rufen Ihr Restaurant zur Prüfung an." in betreiber_client.get(antwort.url).content.decode()
    user = django_user_model.objects.get(username="wirt@example.org")
    assert user.check_password(PASSWORT) and user.password.startswith("pbkdf2_sha256$")
    inhaberschaft = Inhaberschaft.objects.get(betreiber__user=user)
    assert inhaberschaft.status == Pruefstatus.BEANTRAGT and inhaberschaft.restaurant == lokal

    # 2. angemeldet, aber noch nicht bestätigt: sichtbar, nicht bearbeitbar
    assert anmelden(betreiber_client).status_code == 302
    uebersicht = betreiber_client.get(reverse("betreiber:uebersicht")).content.decode()
    assert "Pizzeria Roma" in uebersicht and "beantragt" in uebersicht
    assert betreiber_client.get(reverse("betreiber:restaurant", args=[lokal.pk])).status_code == 404
    assert betreiber_client.get(reverse("betreiber:speisekarte", args=[lokal.pk])).status_code == 404

    # 3. Admin bestätigt nach Rückruf → genau eine Mail an den Betreiber
    antwort = admin_aktion(admin_client, "inhaberschaft_bestaetigen", inhaberschaft)
    assert "Betreiber per E-Mail benachrichtigt" in antwort.content.decode()
    inhaberschaft.refresh_from_db()
    assert inhaberschaft.status == Pruefstatus.BESTAETIGT and inhaberschaft.geprueft_am == timezone.localdate()
    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == ["wirt@example.org"] and "bestätigt" in mail.outbox[0].subject

    # 4. neu anmelden, Gericht mit Allergenen anlegen
    betreiber_client.post(reverse("betreiber:abmelden"))
    assert anmelden(betreiber_client).url == settings.LOGIN_REDIRECT_URL
    antwort = betreiber_client.post(reverse("betreiber:speisekarte", args=[lokal.pk]), gericht_daten())
    assert antwort.status_code == 302
    gericht = Gericht.objects.get(speisekarte__restaurant=lokal)
    assert gericht.allergene == ["glutenhaltiges_getreide", "milch"]
    assert gericht.allergene_angegeben is True
    assert gericht.preis == Decimal("9.50")

    # Gericht bearbeiten (keine Allergene)
    betreiber_client.post(reverse("betreiber:gericht", args=[lokal.pk, gericht.pk]),
                          gericht_daten(name="Margherita groß", allergene=[], keine_allergene="on"))
    gericht.refresh_from_db()
    assert gericht.name == "Margherita groß" and gericht.allergene == [] and gericht.allergene_angegeben

    # 5. Restaurantangaben bearbeiten → betreiberangaben_stand = heute
    assert lokal.betreiberangaben_stand is None
    antwort = betreiber_client.post(reverse("betreiber:restaurant", args=[lokal.pk]), restaurant_daten(zeiten=[
        {"tag": "montag", "von": "11:30", "bis": "14:00"}, {"tag": "freitag", "von": "18:00", "bis": "02:00"}]))
    assert antwort.status_code == 302
    lokal.refresh_from_db()
    assert lokal.name == "Pizzeria Roma am Markt" and lokal.kuechen == ["italienisch"]
    assert lokal.betreiberangaben_stand == timezone.localdate()
    assert sorted(map(str, lokal.oeffnungszeiten.all())) == ["Freitag 18:00–02:00", "Montag 11:30–14:00"]


def test_registrierung_prueft_passwort_und_restaurant(client, lokal):
    antwort = client.post(reverse("betreiber:registrieren"), {
        "name": "X", "kontakt": "0", "email": "x@example.org", "passwort1": "123", "passwort2": "123",
        "restaurant": 999999})
    assert antwort.status_code == 200
    fehler = antwort.context["form"].errors
    assert "passwort1" in fehler and "restaurant" in fehler
    assert not get_user_model().objects.filter(username="x@example.org").exists()


def test_registrierung_suche(client, lokal):
    seite = client.get(reverse("betreiber:registrieren"), {"suche": "konstanz"}).content.decode()
    assert "Pizzeria Roma" in seite


# --------------------------------------------------------------------------- Verwaltungsdialog

def test_zweite_bestaetigung_fehlermeldung(admin_client, lokal, betreiber_factory):
    erster, zweiter = betreiber_factory("erster"), betreiber_factory("zweiter")
    erster.user.email, zweiter.user.email = "erster@example.org", "zweiter@example.org"
    erster.user.save(), zweiter.user.save()
    a = Inhaberschaft.objects.create(restaurant=lokal, betreiber=erster)
    b = Inhaberschaft.objects.create(restaurant=lokal, betreiber=zweiter)
    admin_aktion(admin_client, "inhaberschaft_bestaetigen", a)
    mail.outbox.clear()

    antwort = admin_aktion(admin_client, "inhaberschaft_bestaetigen", b)  # keine Ausnahme
    assert antwort.status_code == 200
    assert "hat bereits eine bestätigte Inhaberschaft" in antwort.content.decode()
    b.refresh_from_db()
    assert b.status == Pruefstatus.BEANTRAGT and b.geprueft_am is None
    assert mail.outbox == []


def test_ablehnen_mail_und_kein_zugriff(client, admin_client, lokal):
    betreiber_client = client.__class__()
    registrieren(betreiber_client, lokal)
    inhaberschaft = Inhaberschaft.objects.get()
    admin_aktion(admin_client, "inhaberschaft_ablehnen", inhaberschaft)
    inhaberschaft.refresh_from_db()
    assert inhaberschaft.status == Pruefstatus.ABGELEHNT
    assert len(mail.outbox) == 1 and "abgelehnt" in mail.outbox[0].subject
    assert mail.outbox[0].to == ["wirt@example.org"]

    anmelden(betreiber_client)
    assert "abgelehnt" in betreiber_client.get(reverse("betreiber:uebersicht")).content.decode()
    assert betreiber_client.get(reverse("betreiber:restaurant", args=[lokal.pk])).status_code == 404
    assert betreiber_client.post(reverse("betreiber:speisekarte", args=[lokal.pk]), gericht_daten()).status_code == 404
    assert not Gericht.objects.exists()


def test_admin_liste_filter_und_spalten(admin_client, lokal, betreiber_factory):
    Inhaberschaft.objects.create(restaurant=lokal, betreiber=betreiber_factory("wirt"))
    seite = admin_client.get(reverse("admin:bestand_inhaberschaft_changelist"), {"status__exact": "beantragt"})
    text = seite.content.decode()
    assert seite.status_code == 200 and "Pizzeria Roma" in text and "wirt" in text
    assert "Inhaberschaft bestätigen (nach Rückruf)" in text and "Inhaberschaft ablehnen" in text


# --------------------------------------------------------------------------- Sperre nach 6 Fehlversuchen

def test_sperre_nach_sechs_fehlversuchen(client, lokal):
    assert settings.AXES_FAILURE_LIMIT == 6
    bestaetigter_betreiber("wirt", lokal)
    for _ in range(5):
        antwort = anmelden(client, "wirt@example.org", "falsch")
        assert antwort.status_code == 200 and "Passwort ist falsch" in antwort.content.decode()
    antwort = anmelden(client, "wirt@example.org", "falsch")  # 6. Fehlversuch → Sperre
    assert antwort.status_code == 429

    # 7. Versuch mit richtigem Passwort: weiterhin gesperrt, deutsche Sperrseite
    antwort = anmelden(client, "wirt@example.org", PASSWORT)
    assert antwort.status_code == 429
    assert "Anmeldung vorübergehend gesperrt" in antwort.content.decode()
    assert "_auth_user_id" not in client.session

    # Sperre gilt je Benutzername, auch von anderer IP
    antwort = client.post(reverse("betreiber:anmelden"), {"username": "wirt@example.org", "password": PASSWORT},
                          REMOTE_ADDR="10.9.9.9")
    assert antwort.status_code == 429

    # nach Ablauf der Sperrzeit (Zeit zurückdrehen) wieder möglich
    AccessAttempt.objects.update(attempt_time=timezone.now() - settings.AXES_COOLOFF_TIME - timedelta(seconds=1))
    antwort = anmelden(client, "wirt@example.org", PASSWORT)
    assert antwort.status_code == 302 and client.session.get("_auth_user_id")


def test_sperre_aufheben_durch_reset(client, lokal):
    bestaetigter_betreiber("wirt", lokal)
    for _ in range(6):
        anmelden(client, "wirt@example.org", "falsch")
    assert anmelden(client, "wirt@example.org", PASSWORT).status_code == 429
    axes_reset(username="wirt@example.org")  # entspricht „axes_reset_username“ bzw. Löschen im Admin
    assert anmelden(client, "wirt@example.org", PASSWORT).status_code == 302


def test_admin_login_ebenfalls_gesperrt(client, db):
    get_user_model().objects.create_superuser("chef", "chef@example.org", "admin-pw-12345!")
    for _ in range(6):
        client.post(reverse("admin:login"), {"username": "chef", "password": "falsch"})
    antwort = client.post(reverse("admin:login"), {"username": "chef", "password": "admin-pw-12345!"})
    assert antwort.status_code == 429 and "_auth_user_id" not in client.session


# --------------------------------------------------------------------------- fremdes Restaurant

def _zustand():
    return (list(Restaurant.objects.order_by("pk").values_list("pk", "name", "betreiberangaben_stand")),
            list(Gericht.objects.order_by("pk").values_list("pk", "name", "preis", "allergene",
                                                            "allergene_angegeben")),
            list(Speisekarte.objects.order_by("pk").values_list("pk", "verweis")))


def test_fremdes_restaurant_immer_404(client, lokal):
    fremd = Restaurant.objects.create(name="Fremdes Lokal", lage=Point(9.18, 47.66, srid=4326))
    bestaetigter_betreiber("fremd", fremd)
    fremde_karte = Speisekarte.objects.create(restaurant=fremd)
    fremdes_gericht = Gericht.objects.create(speisekarte=fremde_karte, name="Fremdgericht", preis=Decimal("5"),
                                             ernaehrungsform="vegan")
    bestaetigter_betreiber("wirt", lokal)
    eigene_karte = Speisekarte.objects.create(restaurant=lokal)
    eigenes_gericht = Gericht.objects.create(speisekarte=eigene_karte, name="Eigen", preis=Decimal("7"),
                                             ernaehrungsform="vegan")
    anmelden(client, "wirt@example.org")
    vorher = _zustand()

    f, g = fremd.pk, fremdes_gericht.pk
    urls = [
        reverse("betreiber:restaurant", args=[f]),
        reverse("betreiber:speisekarte", args=[f]),
        reverse("betreiber:gericht", args=[f, g]),
        reverse("betreiber:gericht_loeschen", args=[f, g]),
        # fremdes Gericht über das eigene Restaurant ansprechen
        reverse("betreiber:gericht", args=[lokal.pk, g]),
        reverse("betreiber:gericht_loeschen", args=[lokal.pk, g]),
        # nicht existierende IDs: gleiche Antwort wie fremde
        reverse("betreiber:restaurant", args=[999999]),
        reverse("betreiber:gericht", args=[lokal.pk, 999999]),
    ]
    post = {**gericht_daten(name="gekapert", preis="1"), "strasse": "x", "kuechen": ["deutsch"],
            "speisekarte_speichern": "", "verweis": "http://boese.example"}
    for url in urls:
        assert client.get(url).status_code in (404, 405), url
        assert client.post(url, post).status_code == 404, url
    assert _zustand() == vorher

    # eigenes Restaurant bleibt erreichbar; Restaurant-ID aus dem Formular wird ignoriert
    assert client.get(reverse("betreiber:speisekarte", args=[lokal.pk])).status_code == 200
    client.post(reverse("betreiber:speisekarte", args=[lokal.pk]),
                {"speisekarte_speichern": "", "bezeichnung": "Karte", "verweis": "", "restaurant": f})
    assert Speisekarte.objects.get(pk=eigene_karte.pk).restaurant == lokal
    assert eigenes_gericht.speisekarte.restaurant == lokal


def test_nur_post_fuer_aenderungen(client, lokal):
    bestaetigter_betreiber("wirt", lokal)
    karte = Speisekarte.objects.create(restaurant=lokal, verweis="https://example.org/karte")
    gericht = Gericht.objects.create(speisekarte=karte, name="Eigen", preis=Decimal("7"), ernaehrungsform="vegan")
    anmelden(client, "wirt@example.org")
    assert client.get(reverse("betreiber:gericht_loeschen", args=[lokal.pk, gericht.pk])).status_code == 405
    assert Gericht.objects.filter(pk=gericht.pk).exists()


def test_csrf_aktiv(lokal):
    from django.test import Client
    csrf_client = Client(enforce_csrf_checks=True)
    bestaetigter_betreiber("wirt", lokal)
    csrf_client.force_login(get_user_model().objects.get(username="wirt@example.org"))
    antwort = csrf_client.post(reverse("betreiber:speisekarte", args=[lokal.pk]), gericht_daten())
    assert antwort.status_code == 403 and not Gericht.objects.exists()


# --------------------------------------------------------------------------- Anmeldung erforderlich

@pytest.mark.parametrize("name, args", [
    ("uebersicht", []), ("restaurant", [1]), ("speisekarte", [1]), ("gericht", [1, 1]),
])
def test_nicht_angemeldet_weiterleitung(client, db, name, args):
    url = reverse(f"betreiber:{name}", args=args)
    antwort = client.get(url)
    assert antwort.status_code == 302 and antwort.url == f"{settings.LOGIN_URL}?next={url}"


# --------------------------------------------------------------------------- Öffnungszeiten

def test_oeffnungszeiten_aendern_loeschen_und_pruefen(client, lokal):
    bestaetigter_betreiber("wirt", lokal)
    zeit = Oeffnungszeit.objects.create(restaurant=lokal, tag="montag", von="11:00", bis="14:00")
    anmelden(client, "wirt@example.org")
    url = reverse("betreiber:restaurant", args=[lokal.pk])
    assert 'type="time"' in client.get(url).content.decode()

    # von = bis → Formularfehler, nichts gespeichert
    antwort = client.post(url, restaurant_daten(zeiten=[
        {"id": zeit.pk, "tag": "montag", "von": "11:00", "bis": "14:00"},
        {"tag": "dienstag", "von": "10:00", "bis": "10:00"}], vorhanden=1))
    assert antwort.status_code == 200 and "dürfen nicht gleich sein" in antwort.content.decode()
    assert lokal.oeffnungszeiten.count() == 1

    # ändern und löschen
    client.post(url, restaurant_daten(zeiten=[
        {"id": zeit.pk, "tag": "montag", "von": "11:00", "bis": "14:00", "DELETE": "on"},
        {"tag": "dienstag", "von": "10:00", "bis": "15:30"}], vorhanden=1))
    assert [str(z) for z in lokal.oeffnungszeiten.all()] == ["Dienstag 10:00–15:30"]


def test_fremde_oeffnungszeit_nicht_aenderbar(client, lokal):
    fremd = Restaurant.objects.create(name="Fremdes Lokal", lage=Point(9.18, 47.66, srid=4326))
    fremde_zeit = Oeffnungszeit.objects.create(restaurant=fremd, tag="montag", von="08:00", bis="12:00")
    bestaetigter_betreiber("wirt", lokal)
    anmelden(client, "wirt@example.org")
    # fremde Öffnungszeit-ID im Formset des eigenen Restaurants: ändern und löschen wirken nie auf die fremde
    url = reverse("betreiber:restaurant", args=[lokal.pk])
    for extra in ({"DELETE": "on"}, {}):
        client.post(url, restaurant_daten(zeiten=[
            {"id": fremde_zeit.pk, "tag": "sonntag", "von": "00:00", "bis": "01:00", **extra}], vorhanden=1))
        fremde_zeit.refresh_from_db()
        assert str(fremde_zeit) == "Montag 08:00–12:00" and fremde_zeit.restaurant == fremd
    assert Oeffnungszeit.objects.filter(restaurant=fremd).count() == 1


# --------------------------------------------------------------------------- Formularregeln

@pytest.mark.parametrize("preis", ["0", "-3.50"])
def test_preis_nicht_positiv_formularfehler(client, lokal, preis):
    bestaetigter_betreiber("wirt", lokal)
    anmelden(client, "wirt@example.org")
    antwort = client.post(reverse("betreiber:speisekarte", args=[lokal.pk]), gericht_daten(preis=preis))
    assert antwort.status_code == 200
    assert "Der Preis muss größer als 0 sein." in antwort.context["form"].errors["preis"]
    assert not Gericht.objects.exists()


def test_allergene_pflichtangabe(client, lokal):
    bestaetigter_betreiber("wirt", lokal)
    anmelden(client, "wirt@example.org")
    url = reverse("betreiber:speisekarte", args=[lokal.pk])
    assert client.post(url, gericht_daten(allergene=[])).status_code == 200  # weder Allergene noch „keine“
    assert client.post(url, gericht_daten(keine_allergene="on")).status_code == 200  # beides
    assert not Gericht.objects.exists()


def test_letztes_gericht_ohne_verweis_nicht_loeschbar(client, lokal):
    bestaetigter_betreiber("wirt", lokal)
    karte = Speisekarte.objects.create(restaurant=lokal)
    gericht = Gericht.objects.create(speisekarte=karte, name="Einzig", preis=Decimal("7"), ernaehrungsform="vegan")
    anmelden(client, "wirt@example.org")
    client.post(reverse("betreiber:gericht_loeschen", args=[lokal.pk, gericht.pk]))
    assert Gericht.objects.filter(pk=gericht.pk).exists()  # {verweis oder mindestens ein Gericht}
    karte.verweis = "https://example.org/karte"
    karte.save()
    client.post(reverse("betreiber:gericht_loeschen", args=[lokal.pk, gericht.pk]))
    assert not Gericht.objects.filter(pk=gericht.pk).exists()
