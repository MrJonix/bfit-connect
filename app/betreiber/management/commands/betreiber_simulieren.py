"""Simuliert, dass sich viele Restaurantbetreiber registrieren und ihre Daten pflegen.

Für echte (aus OSM übernommene) Restaurants um einen Mittelpunkt wird je ein Betreiber angelegt, die Inhaberschaft
bestätigt (wie durch die Verwaltung) und dann wie im Betreiberportal gepflegt: Küchen, Preisniveau, Angebot,
Öffnungszeiten und eine Speisekarte mit Gerichten samt Allergenangaben. Die Gerichte passen zur Art des Restaurants
(Asia → asiatische Gerichte, Café → nur Kaffee und Kuchen …, siehe simulation_katalog.py).

Beispiele:
    python manage.py betreiber_simulieren --anzahl 200
    python manage.py betreiber_simulieren --loeschen          # nur die simulierten Daten entfernen

Nach --loeschen stellt ein Übernahmelauf (uebernahme) die OSM-Küchen und das OSM-Angebot wieder her.
Die simulierten Konten haben kein nutzbares Passwort (Anmeldung nicht möglich) und eine Adresse @betreiber.example.
"""
import random
from collections import Counter
from datetime import time as uhrzeit
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.contrib.auth import get_user_model
from django.contrib.gis.geos import Point
from django.contrib.gis.measure import D
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from bestand.models import (
    Gericht,
    Inhaberschaft,
    Oeffnungszeit,
    Pruefstatus,
    Restaurant,
    Restaurantbetreiber,
    Speisekarte,
    Wochentag,
)
from betreiber import simulation_katalog as katalog

DOMAIN = "betreiber.example"
KARTE_BEZEICHNUNG = "Speisekarte (Simulation)"
TAGE = list(Wochentag.values)  # 0 = Montag … 6 = Sonntag


def _preis(grundpreis, niveau, zufall):
    wert = Decimal(str(grundpreis)) * Decimal(str(katalog.PREISFAKTOR[niveau]))
    wert *= Decimal(str(zufall.uniform(0.92, 1.08)))
    # auf 10 Cent runden, gern auf ,50 oder ,90 enden lassen
    wert = (wert * 10).quantize(Decimal(1), rounding=ROUND_HALF_UP) / 10
    if wert >= 5 and zufall.random() < 0.6:
        wert = wert.quantize(Decimal(1)) - Decimal(zufall.choice(["0.10", "0.50"]))
    return max(wert, Decimal("1.00"))


def _zeit(text, verschiebung_min=0):
    stunde, minute = map(int, text.split(":"))
    gesamt = (stunde * 60 + minute + verschiebung_min) % (24 * 60)
    return uhrzeit(gesamt // 60, gesamt % 60)


def _oeffnungszeiten(restaurant, art, zufall):
    muster = katalog.OEFFNUNGSZEITEN.get(art, katalog.OEFFNUNGSZEITEN["standard"])
    ruhetag_tausch = zufall.random() < 0.3  # manche haben Montag statt Sonntag/Dienstag zu
    spaeter = zufall.choice([0, 0, 30, -30, 60])
    zeiten = []
    for tage, von, bis in muster:
        for tag in tage:
            if ruhetag_tausch and tag == 6 and 0 not in tage:
                tag = 0
            # Abendschicht variiert etwas, Mittag bleibt
            verschiebung = spaeter if von >= "16:00" or bis in ("22:00", "22:30", "23:00") else 0
            zeiten.append(Oeffnungszeit(restaurant=restaurant, tag=TAGE[tag], von=_zeit(von),
                                        bis=_zeit(bis, verschiebung)))
    return zeiten


def _gerichte(karte, art, niveau, zufall):
    vorlage = katalog.GERICHTE[art]
    anzahl = min(len(vorlage), zufall.randint(max(6, len(vorlage) * 2 // 3), len(vorlage)))
    gerichte = []
    for name, beschreibung, form, allergene, grundpreis in zufall.sample(vorlage, anzahl):
        gerichte.append(Gericht(
            speisekarte=karte, name=name, beschreibung=beschreibung,
            preis=_preis(grundpreis, niveau, zufall),
            ernaehrungsform=katalog.FORMEN[form],
            allergene=[katalog.ALLERGEN_KUERZEL[k] for k in allergene.split(",") if k],
            allergene_angegeben=True,  # im Portal Pflicht (Checkbox „keine Allergene“ oder Auswahl)
        ))
    return gerichte


class Command(BaseCommand):
    help = "Simuliert Betreiber-Registrierungen mit Speisekarten, Allergenen und Öffnungszeiten."

    def add_arguments(self, parser):
        parser.add_argument("--anzahl", type=int, default=200, help="Anzahl Betreiber (Standard 200)")
        parser.add_argument("--lat", type=float, default=47.6640, help="Mittelpunkt (Standard Konstanz)")
        parser.add_argument("--lon", type=float, default=9.1750)
        parser.add_argument("--umkreis", type=int, default=8000, help="Umkreis in m (Standard 8000)")
        parser.add_argument("--anteil-offen", type=float, default=0.1,
                            help="Anteil Anträge, die noch nicht bestätigt sind (Standard 0.1)")
        parser.add_argument("--seed", type=int, default=7)
        parser.add_argument("--loeschen", action="store_true",
                            help="nur die bisher simulierten Betreiber und ihre Daten entfernen")

    def handle(self, *args, **opt):
        geloescht = self._loeschen()
        self.stdout.write(f"Entfernt: {geloescht} simulierte Betreiber (samt Speisekarten und Öffnungszeiten).")
        if opt["loeschen"]:
            return
        with transaction.atomic():
            self._simulieren(opt)

    # ------------------------------------------------------------------ Löschen

    def _loeschen(self):
        User = get_user_model()
        sim_user = User.objects.filter(username__endswith=f"@{DOMAIN}")
        restaurant_ids = list(Inhaberschaft.objects.filter(betreiber__user__in=sim_user)
                              .values_list("restaurant_id", flat=True))
        with transaction.atomic():
            # diese Restaurants hatten vorher keinen Betreiber: alle Gerichte stammen aus der Simulation
            Gericht.objects.filter(speisekarte__restaurant_id__in=restaurant_ids).delete()
            Speisekarte.objects.filter(restaurant_id__in=restaurant_ids, bezeichnung=KARTE_BEZEICHNUNG).delete()
            # Öffnungszeiten stammen bei diesen Restaurants nur aus der Simulation (OSM liefert keine)
            Oeffnungszeit.objects.filter(restaurant_id__in=restaurant_ids).delete()
            # preisniveau liefert OSM nicht; Küchen/Angebot stellt der nächste Übernahmelauf wieder her
            Restaurant.objects.filter(id__in=restaurant_ids).update(betreiberangaben_stand=None, preisniveau=None)
            anzahl = sim_user.count()
            sim_user.delete()  # löscht Betreiber und Inhaberschaften mit (CASCADE)
        return anzahl

    # ------------------------------------------------------------------ Simulieren

    def _simulieren(self, opt):
        zufall = random.Random(opt["seed"])
        mitte = Point(opt["lon"], opt["lat"], srid=4326)
        kandidaten = list(
            Restaurant.objects.filter(lage__dwithin=(mitte, D(m=opt["umkreis"])),
                                      inhaberschaften__isnull=True, moegliche_dublette_von__isnull=True)
            .order_by("id")
        )
        zufall.shuffle(kandidaten)
        auswahl = kandidaten[: opt["anzahl"]]
        User = get_user_model()
        heute = timezone.localdate()
        arten, bestaetigt, offen, gerichte_gesamt = Counter(), 0, 0, 0
        zeiten, gerichte = [], []

        for nr, restaurant in enumerate(auswahl, start=1):
            vorname, nachname = zufall.choice(katalog.VORNAMEN), zufall.choice(katalog.NACHNAMEN)
            email = f"{vorname}.{nachname}.{nr}@{DOMAIN}".lower()
            benutzer = User(username=email, email=email, first_name=vorname, last_name=nachname)
            benutzer.set_unusable_password()
            benutzer.save()
            betreiber = Restaurantbetreiber.objects.create(
                user=benutzer, name=f"{vorname} {nachname}",
                kontakt=f"07531 {zufall.randint(10000, 999999)}")
            beantragt = heute - timedelta(days=zufall.randint(3, 120))

            if zufall.random() < opt["anteil_offen"]:
                # Antrag liegt noch bei der Verwaltung: Betreiber kann noch nichts pflegen
                Inhaberschaft.objects.create(restaurant=restaurant, betreiber=betreiber, beantragt_am=beantragt)
                offen += 1
                continue

            Inhaberschaft.objects.create(
                restaurant=restaurant, betreiber=betreiber, status=Pruefstatus.BESTAETIGT,
                beantragt_am=beantragt, geprueft_am=beantragt + timedelta(days=zufall.randint(0, 3)))
            bestaetigt += 1

            art = katalog.art_bestimmen(restaurant.kuechen, restaurant.name)
            arten[art] += 1
            niveau = zufall.choice(katalog.PREISNIVEAU_JE_ART[art])
            if not [k for k in restaurant.kuechen if k != "sonstige"]:
                restaurant.kuechen = [katalog.KUECHE_JE_ART[art]]
            restaurant.preisniveau = niveau

            # wie im Portal: vorhandene Speisekarte (z. B. aus OSM mit Verweis) weiterverwenden
            stand = beantragt + timedelta(days=zufall.randint(1, 10))
            karte = restaurant.speisekarten.order_by("pk").first()
            if karte is None:
                karte = Speisekarte.objects.create(restaurant=restaurant, bezeichnung=KARTE_BEZEICHNUNG, stand=stand)
            else:
                karte.stand = stand
                karte.save(update_fields=["stand"])
            neue_gerichte = _gerichte(karte, art, niveau, zufall)
            gerichte += neue_gerichte
            gerichte_gesamt += len(neue_gerichte)
            restaurant.angebot = sorted({g.ernaehrungsform for g in neue_gerichte})
            restaurant.betreiberangaben_stand = karte.stand
            restaurant.save(update_fields=["kuechen", "preisniveau", "angebot", "betreiberangaben_stand"])

            Oeffnungszeit.objects.filter(restaurant=restaurant).delete()
            zeiten += _oeffnungszeiten(restaurant, art, zufall)

        Gericht.objects.bulk_create(gerichte, batch_size=1000)
        Oeffnungszeit.objects.bulk_create(zeiten, batch_size=1000)

        self.stdout.write(self.style.SUCCESS(
            f"{len(auswahl)} Betreiber registriert (von {len(kandidaten)} freien Restaurants im Umkreis "
            f"{opt['umkreis']} m): {bestaetigt} bestätigt mit {gerichte_gesamt} Gerichten und "
            f"{len(zeiten)} Öffnungszeiten, {offen} Anträge noch offen."))
        self.stdout.write("Arten: " + ", ".join(f"{a} {n}" for a, n in arten.most_common()))
