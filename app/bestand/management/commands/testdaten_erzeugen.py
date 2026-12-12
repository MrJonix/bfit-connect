"""Erzeugt reproduzierbare Testdaten für P1 (Suche).

Beispiel:
    python manage.py testdaten_erzeugen --restaurants 1700 --gerichte 50 --seed 42 --loeschen
"""
import math
import random
import time
from datetime import time as uhrzeit
from datetime import timedelta
from decimal import Decimal

from django.contrib.gis.geos import Point
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from bestand.models import (
    Allergen,
    Datenbezug,
    Ernaehrungsform,
    ExterneDatenquelle,
    Gericht,
    Inhaberschaft,
    Kueche,
    Oeffnungszeit,
    Preisniveau,
    Restaurant,
    Speisekarte,
    Wochentag,
)

# Konstanz Zentrum
ZENTRUM_LAT = 47.6603
ZENTRUM_LON = 9.1758
RADIUS_M = 10_000
# WGS84-Ellipsoid: Krümmungsradien am Zentrum, damit 10 km auch geodätisch eingehalten werden
_A, _E2 = 6_378_137.0, 6.69437999014e-3
_SIN2 = math.sin(math.radians(ZENTRUM_LAT)) ** 2
MERIDIANRADIUS_M = _A * (1 - _E2) / (1 - _E2 * _SIN2) ** 1.5
QUERKRUEMMUNGSRADIUS_M = _A / math.sqrt(1 - _E2 * _SIN2)

QUELLE_BEZEICHNUNG = "Testdaten"
QUELLE_RANG = 99
BATCH = 5_000

# Anteile laut Vorgabe
ANTEIL_VEGAN = 0.15
ANTEIL_VEGETARISCH = 0.25
ANTEIL_OHNE_ALLERGENANGABE = 0.10
ANTEIL_VERALTET = 0.15

# --------------------------------------------------------------------------- Namensbausteine

NAMEN = {
    Kueche.DEUTSCH: (["Gasthaus", "Wirtshaus", "Brauhaus", "Gaststätte", "Landgasthof"],
                     ["Zum Adler", "Zur Krone", "Seeblick", "Hirschen", "Linde", "Ochsen", "Schwanen"]),
    Kueche.ITALIENISCH: (["Pizzeria", "Trattoria", "Osteria", "Ristorante"],
                         ["Da Mario", "Bella Napoli", "La Piazza", "Roma", "Toscana", "Il Porto"]),
    Kueche.GRIECHISCH: (["Taverna", "Restaurant"], ["Olympia", "Akropolis", "Mykonos", "Santorini", "Zorbas"]),
    Kueche.TUERKISCH: (["Kebap-Haus", "Grill", "Restaurant"], ["Istanbul", "Anatolia", "Bosporus", "Kapadokya"]),
    Kueche.SPANISCH: (["Bodega", "Tapas-Bar"], ["El Toro", "Sevilla", "La Bodeguita", "Casa Pepe"]),
    Kueche.FRANZOESISCH: (["Bistro", "Brasserie"], ["Le Lac", "Chez Pierre", "Petit Paris", "Lyon"]),
    Kueche.INDISCH: (["Restaurant", "Curry-Haus"], ["Taj Mahal", "Ganesha", "Maharaja", "Bombay"]),
    Kueche.CHINESISCH: (["China-Restaurant", "Restaurant"], ["Peking", "Mandarin", "Goldener Drache", "Lotus"]),
    Kueche.JAPANISCH: (["Sushi-Bar", "Ramen-Bar", "Izakaya"], ["Sakura", "Fuji", "Kyoto", "Tokio"]),
    Kueche.THAILAENDISCH: (["Thai-Restaurant", "Thai-Imbiss"], ["Bangkok", "Siam", "Phuket", "Chiang Mai"]),
    Kueche.VIETNAMESISCH: (["Restaurant", "Pho-Bar"], ["Saigon", "Hanoi", "Mekong", "Hoi An"]),
    Kueche.MEXIKANISCH: (["Cantina", "Taqueria"], ["Mexicana", "Azteca", "El Sombrero", "Oaxaca"]),
    Kueche.AMERIKANISCH: (["Diner", "Burger-Bar", "Steakhouse"], ["Route 66", "Texas", "Brooklyn", "Liberty"]),
    Kueche.SONSTIGE: (["Café", "Bistro", "Imbiss"], ["Am Hafen", "Seestern", "Altstadt", "Rheintor"]),
}

GERICHTE = {
    Ernaehrungsform.VEGAN: ["Gemüsecurry", "Falafel-Teller", "Linsen-Dal", "Tofu-Bowl", "Ofengemüse",
                            "Pasta Arrabbiata", "Chili sin Carne", "Bratnudeln mit Gemüse", "Hummus-Teller"],
    Ernaehrungsform.VEGETARISCH: ["Käsespätzle", "Pizza Margherita", "Gemüselasagne", "Spinatknödel",
                                  "Halloumi-Salat", "Omelett", "Flammkuchen", "Risotto ai Funghi"],
    Ernaehrungsform.OMNIVOR: ["Wiener Schnitzel", "Rinderroulade", "Felchenfilet", "Pizza Salami",
                              "Hähnchen-Curry", "Döner-Teller", "Cheeseburger", "Sushi-Platte",
                              "Spaghetti Bolognese", "Zwiebelrostbraten", "Gyros-Teller"],
}
ZUSAETZE = ["", "", " nach Art des Hauses", " mit Salat", " (klein)", " (groß)", " mit Beilage"]

TIERISCHE_ALLERGENE = {Allergen.EIER, Allergen.MILCH, Allergen.FISCH, Allergen.KREBSTIERE, Allergen.WEICHTIERE}
ALLERGENE_VEGAN = [a for a in Allergen.values if a not in TIERISCHE_ALLERGENE]
ALLERGENE_VEGETARISCH = [a for a in Allergen.values
                         if a not in {Allergen.FISCH, Allergen.KREBSTIERE, Allergen.WEICHTIERE}]
ALLERGENE_ALLE = list(Allergen.values)

PREISSPANNE = {
    Preisniveau.GUENSTIG: (5, 12),
    Preisniveau.MITTEL: (9, 20),
    Preisniveau.TEUER: (16, 35),
    Preisniveau.SEHR_TEUER: (28, 65),
}

STRASSEN = ["Marktstätte", "Hussenstraße", "Rosgartenstraße", "Bodanstraße", "Seestraße",
            "Wessenbergstraße", "Zollernstraße", "Gottlieber Straße", "Mainaustraße", "Fürstenbergstraße"]
POSTLEITZAHLEN = ["78462", "78464", "78465", "78467"]

OEFFNUNGSMUSTER = [
    [(uhrzeit(11, 30), uhrzeit(22, 0))],
    [(uhrzeit(11, 0), uhrzeit(14, 30)), (uhrzeit(17, 30), uhrzeit(22, 30))],
    [(uhrzeit(17, 0), uhrzeit(0, 30))],   # bis vor von: endet am Folgetag
    [(uhrzeit(8, 0), uhrzeit(18, 0))],
]


def zufallspunkt(rng):
    """Gleichverteilter Punkt im Kreis um das Zentrum (lon, lat)."""
    r = RADIUS_M * math.sqrt(rng.random())
    winkel = rng.random() * 2 * math.pi
    dlat = (r * math.cos(winkel)) / MERIDIANRADIUS_M
    dlon = (r * math.sin(winkel)) / (QUERKRUEMMUNGSRADIUS_M * math.cos(math.radians(ZENTRUM_LAT)))
    return ZENTRUM_LON + math.degrees(dlon), ZENTRUM_LAT + math.degrees(dlat)


class Command(BaseCommand):
    help = "Erzeugt reproduzierbare Testdaten (Restaurants, Speisekarten, Gerichte) um Konstanz."

    def add_arguments(self, parser):
        parser.add_argument("--restaurants", type=int, default=1700)
        parser.add_argument("--gerichte", type=int, default=50, help="Gerichte je Restaurant")
        parser.add_argument("--seed", type=int, default=42)
        parser.add_argument("--loeschen", action="store_true",
                            help="vorher alle Restaurants der Quelle „Testdaten“ löschen")

    def handle(self, *args, **opts):
        if opts["restaurants"] < 0 or opts["gerichte"] < 0:
            raise CommandError("Anzahlen müssen ≥ 0 sein.")
        start = time.perf_counter()
        with transaction.atomic():
            quelle, _ = ExterneDatenquelle.objects.get_or_create(
                bezeichnung=QUELLE_BEZEICHNUNG,
                defaults={"rang": QUELLE_RANG, "erlaubte_speicherdauer": timedelta(days=365)},
            )
            if opts["loeschen"]:
                self._loeschen(quelle)
            anzahl = self._erzeugen(quelle, opts["restaurants"], opts["gerichte"], opts["seed"])
        dauer = time.perf_counter() - start
        self.stdout.write(self.style.SUCCESS(
            f"Erzeugt in {dauer:.1f} s: {anzahl['restaurants']} Restaurants, "
            f"{anzahl['speisekarten']} Speisekarten, {anzahl['gerichte']} Gerichte, "
            f"{anzahl['oeffnungszeiten']} Öffnungszeiten, {anzahl['datenbezuege']} Datenbezüge."
        ))
        self.stdout.write(
            f"Bestand gesamt: {Restaurant.objects.count()} Restaurants, {Gericht.objects.count()} Gerichte."
        )

    def _loeschen(self, quelle):
        """Löscht Testdaten-Restaurants samt abhängiger Objekte (Kinder zuerst, schnell)."""
        ids = list(Restaurant.objects.filter(datenbezuege__quelle=quelle).values_list("id", flat=True))
        Gericht.objects.filter(speisekarte__restaurant_id__in=ids).delete()
        Speisekarte.objects.filter(restaurant_id__in=ids).delete()
        Oeffnungszeit.objects.filter(restaurant_id__in=ids).delete()
        Inhaberschaft.objects.filter(restaurant_id__in=ids).delete()
        Datenbezug.objects.filter(restaurant_id__in=ids).delete()
        Restaurant.objects.filter(moegliche_dublette_von_id__in=ids).update(moegliche_dublette_von=None)
        anzahl, _ = Restaurant.objects.filter(id__in=ids).delete()
        self.stdout.write(f"Gelöscht: {len(ids)} Testdaten-Restaurants.")

    def _erzeugen(self, quelle, n_restaurants, n_gerichte, seed):
        rng = random.Random(seed)
        heute = timezone.localdate()
        jetzt = timezone.now()
        kuechen_werte = list(Kueche.values)
        preis_werte = list(Preisniveau.values)
        tage = list(Wochentag.values)
        # externe Kennungen fortlaufend, damit wiederholte Läufe ohne --loeschen nicht kollidieren
        kennung_start = Datenbezug.objects.filter(quelle=quelle).count()

        # --- Restaurants (Gerichte vorab würfeln, damit „angebot“ dazu passt)
        restaurants, plaene = [], []
        for i in range(n_restaurants):
            kuechen = rng.sample(kuechen_werte, rng.choice([1, 1, 2]))
            praefixe, kerne = NAMEN[kuechen[0]]
            name = f"{rng.choice(praefixe)} {rng.choice(kerne)}"
            lon, lat = zufallspunkt(rng)
            preisniveau = rng.choice(preis_werte)
            gerichte = [self._gericht_plan(rng, preisniveau, heute) for _ in range(n_gerichte)]
            angebot = sorted({g["ernaehrungsform"] for g in gerichte},
                             key=list(Ernaehrungsform.values).index)
            restaurants.append(Restaurant(
                name=name,
                lage=Point(lon, lat, srid=4326),
                strasse=rng.choice(STRASSEN),
                hausnummer=str(rng.randint(1, 120)),
                postleitzahl=rng.choice(POSTLEITZAHLEN),
                ort="Konstanz",
                kuechen=kuechen,
                preisniveau=preisniveau,
                angebot=angebot,
            ))
            ruhetag = rng.choice(tage + [None])  # manche ohne Ruhetag
            plaene.append((gerichte, rng.choice(OEFFNUNGSMUSTER), ruhetag))

        Restaurant.objects.bulk_create(restaurants, batch_size=BATCH)

        speisekarten, oeffnungszeiten, datenbezuege = [], [], []
        for i, (restaurant, (_, muster, ruhetag)) in enumerate(zip(restaurants, plaene)):
            speisekarten.append(Speisekarte(restaurant=restaurant, stand=heute))
            for tag in tage:
                if tag != ruhetag:
                    oeffnungszeiten.extend(Oeffnungszeit(restaurant=restaurant, tag=tag, von=v, bis=b)
                                           for v, b in muster)
            datenbezuege.append(Datenbezug(restaurant=restaurant, quelle=quelle,
                                           externe_kennung=f"test-{kennung_start + i}", abgerufen_am=jetzt))
        Speisekarte.objects.bulk_create(speisekarten, batch_size=BATCH)
        Oeffnungszeit.objects.bulk_create(oeffnungszeiten, batch_size=BATCH)
        Datenbezug.objects.bulk_create(datenbezuege, batch_size=BATCH)

        # --- Gerichte in Batches
        anzahl_gerichte, puffer = 0, []
        for speisekarte, (gerichte, _, _) in zip(speisekarten, plaene):
            for g in gerichte:
                puffer.append(Gericht(speisekarte=speisekarte, **g))
            if len(puffer) >= BATCH:
                Gericht.objects.bulk_create(puffer, batch_size=BATCH)
                anzahl_gerichte += len(puffer)
                puffer = []
        if puffer:
            Gericht.objects.bulk_create(puffer, batch_size=BATCH)
            anzahl_gerichte += len(puffer)

        return {
            "restaurants": len(restaurants),
            "speisekarten": len(speisekarten),
            "gerichte": anzahl_gerichte,
            "oeffnungszeiten": len(oeffnungszeiten),
            "datenbezuege": len(datenbezuege),
        }

    @staticmethod
    def _gericht_plan(rng, preisniveau, heute):
        """Würfelt die Felder eines Gerichts (ohne Speisekarte)."""
        z = rng.random()
        if z < ANTEIL_VEGAN:
            form, pool = Ernaehrungsform.VEGAN, ALLERGENE_VEGAN
        elif z < ANTEIL_VEGAN + ANTEIL_VEGETARISCH:
            form, pool = Ernaehrungsform.VEGETARISCH, ALLERGENE_VEGETARISCH
        else:
            form, pool = Ernaehrungsform.OMNIVOR, ALLERGENE_ALLE
        allergene = sorted(rng.sample(pool, rng.randint(0, 3)), key=ALLERGENE_ALLE.index)
        if rng.random() < ANTEIL_VERALTET:
            bestaetigt = heute - timedelta(days=rng.randint(181, 720))
        else:
            bestaetigt = heute - timedelta(days=rng.randint(0, 179))
        unten, oben = PREISSPANNE[preisniveau]
        preis = Decimal(rng.randint(unten * 10, oben * 10)) / 10 + Decimal("0.00")
        return {
            "name": rng.choice(GERICHTE[form]) + rng.choice(ZUSAETZE),
            "preis": preis.quantize(Decimal("0.01")),
            "ernaehrungsform": form.value,
            "allergene": allergene,
            "allergene_angegeben": rng.random() >= ANTEIL_OHNE_ALLERGENANGABE,
            "zuletzt_bestaetigt_am": bestaetigt,
        }
