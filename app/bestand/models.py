"""Fachklassenmodell von BFIT-Connect (gemeinsame Basis für P1–P4).

Bewusst NICHT angelegt (Version 2 bzw. nicht gespeichert): Reservierungsanfrage,
Reservierungsplattform, Pflegeerinnerung, Suchanfrage, Filter, Treffer, Weg.
"""
from datetime import timedelta

from django.conf import settings
from django.contrib.gis.db import models
from django.contrib.postgres.fields import ArrayField
from django.core.validators import MinValueValidator
from django.db.models import Q
from django.utils import timezone


# --------------------------------------------------------------------------- Aufzählungen

class Preisniveau(models.TextChoices):
    GUENSTIG = "guenstig", "günstig"
    MITTEL = "mittel", "mittel"
    TEUER = "teuer", "teuer"
    SEHR_TEUER = "sehr_teuer", "sehr teuer"


class Ernaehrungsform(models.TextChoices):
    VEGAN = "vegan", "vegan"
    VEGETARISCH = "vegetarisch", "vegetarisch"
    OMNIVOR = "omnivor", "omnivor"


class Fortbewegungsart(models.TextChoices):
    # wird nicht gespeichert, aber von P2 (Weg) verwendet
    ZU_FUSS = "zu_fuss", "zu Fuß"
    MIT_FAHRZEUG = "mit_fahrzeug", "mit Fahrzeug"


class Pruefstatus(models.TextChoices):
    BEANTRAGT = "beantragt", "beantragt"
    BESTAETIGT = "bestaetigt", "bestätigt"
    ABGELEHNT = "abgelehnt", "abgelehnt"


class Kueche(models.TextChoices):
    DEUTSCH = "deutsch", "deutsch"
    ITALIENISCH = "italienisch", "italienisch"
    GRIECHISCH = "griechisch", "griechisch"
    TUERKISCH = "tuerkisch", "türkisch"
    SPANISCH = "spanisch", "spanisch"
    FRANZOESISCH = "franzoesisch", "französisch"
    INDISCH = "indisch", "indisch"
    CHINESISCH = "chinesisch", "chinesisch"
    JAPANISCH = "japanisch", "japanisch"
    THAILAENDISCH = "thailaendisch", "thailändisch"
    VIETNAMESISCH = "vietnamesisch", "vietnamesisch"
    MEXIKANISCH = "mexikanisch", "mexikanisch"
    AMERIKANISCH = "amerikanisch", "amerikanisch"
    SONSTIGE = "sonstige", "sonstige"


class Allergen(models.TextChoices):
    """Die 14 Hauptallergene nach LMIV Anhang II."""

    GLUTENHALTIGES_GETREIDE = "glutenhaltiges_getreide", "glutenhaltiges Getreide"
    KREBSTIERE = "krebstiere", "Krebstiere"
    EIER = "eier", "Eier"
    FISCH = "fisch", "Fisch"
    ERDNUESSE = "erdnuesse", "Erdnüsse"
    SOJABOHNEN = "sojabohnen", "Sojabohnen"
    MILCH = "milch", "Milch"
    SCHALENFRUECHTE = "schalenfruechte", "Schalenfrüchte"
    SELLERIE = "sellerie", "Sellerie"
    SENF = "senf", "Senf"
    SESAMSAMEN = "sesamsamen", "Sesamsamen"
    SCHWEFELDIOXID_UND_SULFITE = "schwefeldioxid_und_sulfite", "Schwefeldioxid und Sulfite"
    LUPINEN = "lupinen", "Lupinen"
    WEICHTIERE = "weichtiere", "Weichtiere"


class Wochentag(models.TextChoices):
    MONTAG = "montag", "Montag"
    DIENSTAG = "dienstag", "Dienstag"
    MITTWOCH = "mittwoch", "Mittwoch"
    DONNERSTAG = "donnerstag", "Donnerstag"
    FREITAG = "freitag", "Freitag"
    SAMSTAG = "samstag", "Samstag"
    SONNTAG = "sonntag", "Sonntag"


# --------------------------------------------------------------------------- Klassen

class ExterneDatenquelle(models.Model):
    """Externe Quelle für Restaurantdaten; kleinerer Rang = höhere Priorität."""

    bezeichnung = models.CharField(max_length=200)
    rang = models.PositiveIntegerField(unique=True, validators=[MinValueValidator(1)])
    aktiv = models.BooleanField(default=True)
    # wie lange abgerufene Daten gespeichert werden dürfen (Lizenz/Nutzungsbedingungen)
    erlaubte_speicherdauer = models.DurationField()

    class Meta:
        verbose_name = "externe Datenquelle"
        verbose_name_plural = "externe Datenquellen"
        ordering = ["rang"]
        constraints = [
            models.CheckConstraint(condition=Q(rang__gte=1), name="datenquelle_rang_mind_1"),
        ]

    def __str__(self):
        return f"{self.bezeichnung} (Rang {self.rang})"


class Restaurant(models.Model):
    name = models.CharField(max_length=200)
    # WGS84, geography=True: Abstände in Metern; spatial_index ist standardmäßig aktiv (GiST)
    lage = models.PointField(geography=True, srid=4326, spatial_index=True)

    # Adresse (optional, Einzelfelder)
    strasse = models.CharField(max_length=200, blank=True)
    hausnummer = models.CharField(max_length=20, blank=True)
    postleitzahl = models.CharField(max_length=10, blank=True)
    ort = models.CharField(max_length=100, blank=True)
    land = models.CharField(max_length=100, default="Deutschland", blank=True)

    kuechen = ArrayField(
        models.CharField(max_length=20, choices=Kueche.choices), default=list, blank=True
    )
    preisniveau = models.CharField(
        max_length=20, choices=Preisniveau.choices, blank=True, null=True
    )
    angebot = ArrayField(
        models.CharField(max_length=20, choices=Ernaehrungsform.choices), default=list, blank=True
    )
    # Datum der letzten Angaben durch den Restaurantbetreiber
    betreiberangaben_stand = models.DateField(blank=True, null=True)
    # P3: „Doppeleintrag markiert“ (< 50 m, gleicher Name)
    moegliche_dublette_von = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name="moegliche_dubletten",
    )
    # anzahl_veganer_gerichte: wird in P1 als Annotation ergänzt

    class Meta:
        verbose_name = "Restaurant"
        verbose_name_plural = "Restaurants"

    def __str__(self):
        return self.name


class Oeffnungszeit(models.Model):
    restaurant = models.ForeignKey(
        Restaurant, on_delete=models.CASCADE, related_name="oeffnungszeiten"
    )
    tag = models.CharField(max_length=10, choices=Wochentag.choices)
    von = models.TimeField()
    # bis vor von: endet am Folgetag
    bis = models.TimeField()

    class Meta:
        verbose_name = "Öffnungszeit"
        verbose_name_plural = "Öffnungszeiten"

    def __str__(self):
        return f"{self.get_tag_display()} {self.von:%H:%M}–{self.bis:%H:%M}"


class Speisekarte(models.Model):
    # Komposition: Speisekarte existiert nur mit ihrem Restaurant
    restaurant = models.ForeignKey(
        Restaurant, on_delete=models.CASCADE, related_name="speisekarten"
    )
    bezeichnung = models.CharField(max_length=200, default="Speisekarte")
    verweis = models.CharField(max_length=500, blank=True)  # URL oder Text
    stand = models.DateField(default=timezone.localdate)

    class Meta:
        verbose_name = "Speisekarte"
        verbose_name_plural = "Speisekarten"

    def __str__(self):
        return f"{self.bezeichnung} – {self.restaurant}"


class Gericht(models.Model):
    # Allergenangaben gelten nur so lange als aktuell
    PFLEGEINTERVALL = timedelta(days=180)

    speisekarte = models.ForeignKey(
        Speisekarte, on_delete=models.CASCADE, related_name="gerichte"
    )
    name = models.CharField(max_length=200)
    beschreibung = models.TextField(blank=True)
    preis = models.DecimalField(max_digits=8, decimal_places=2)
    ernaehrungsform = models.CharField(max_length=20, choices=Ernaehrungsform.choices)
    allergene = ArrayField(
        models.CharField(max_length=30, choices=Allergen.choices),
        size=14,
        default=list,
        blank=True,
    )
    allergene_angegeben = models.BooleanField(default=False)
    zuletzt_bestaetigt_am = models.DateField(default=timezone.localdate)

    class Meta:
        verbose_name = "Gericht"
        verbose_name_plural = "Gerichte"
        constraints = [
            models.CheckConstraint(condition=Q(preis__gt=0), name="gericht_preis_positiv"),
        ]

    def __str__(self):
        return self.name

    @property
    def allergenangabe_aktuell(self):
        """Allergene sind angegeben und nicht älter als PFLEGEINTERVALL."""
        if not self.allergene_angegeben:
            return False
        return timezone.localdate() - self.zuletzt_bestaetigt_am <= self.PFLEGEINTERVALL

    def bestaetigen(self):
        """Betreiber bestätigt die Angaben: setzt zuletzt_bestaetigt_am auf heute."""
        self.zuletzt_bestaetigt_am = timezone.localdate()


class Datenbezug(models.Model):
    """Herkunft eines Restaurants aus einer externen Datenquelle."""

    restaurant = models.ForeignKey(
        Restaurant, on_delete=models.CASCADE, related_name="datenbezuege"
    )
    quelle = models.ForeignKey(
        ExterneDatenquelle, on_delete=models.PROTECT, related_name="datenbezuege"
    )
    externe_kennung = models.CharField(max_length=200)
    abgerufen_am = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "Datenbezug"
        verbose_name_plural = "Datenbezüge"
        constraints = [
            models.UniqueConstraint(
                fields=["quelle", "externe_kennung"], name="datenbezug_quelle_kennung_eindeutig"
            ),
        ]

    def __str__(self):
        return f"{self.quelle.bezeichnung}:{self.externe_kennung}"

    def ist_veraltet(self):
        """True, wenn die erlaubte Speicherdauer der Quelle überschritten ist."""
        return self.abgerufen_am + self.quelle.erlaubte_speicherdauer < timezone.now()


class Restaurantbetreiber(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="restaurantbetreiber"
    )
    name = models.CharField(max_length=200)
    kontakt = models.CharField(max_length=200)

    class Meta:
        verbose_name = "Restaurantbetreiber"
        verbose_name_plural = "Restaurantbetreiber"

    def __str__(self):
        return self.name


class Inhaberschaft(models.Model):
    """Antrag bzw. bestätigte Zuordnung Betreiber ↔ Restaurant (Prüfung durch Admin)."""

    restaurant = models.ForeignKey(
        Restaurant, on_delete=models.CASCADE, related_name="inhaberschaften"
    )
    betreiber = models.ForeignKey(
        Restaurantbetreiber, on_delete=models.CASCADE, related_name="inhaberschaften"
    )
    status = models.CharField(
        max_length=20, choices=Pruefstatus.choices, default=Pruefstatus.BEANTRAGT
    )
    beantragt_am = models.DateField(default=timezone.localdate)
    geprueft_am = models.DateField(blank=True, null=True)

    class Meta:
        verbose_name = "Inhaberschaft"
        verbose_name_plural = "Inhaberschaften"
        constraints = [
            # je Restaurant höchstens eine bestätigte Inhaberschaft
            models.UniqueConstraint(
                fields=["restaurant"],
                condition=Q(status="bestaetigt"),
                name="inhaberschaft_eine_bestaetigte_je_restaurant",
            ),
        ]

    def __str__(self):
        return f"{self.betreiber} → {self.restaurant} ({self.get_status_display()})"

    def bestaetigen(self):
        """Admin bestätigt den Antrag (speichert nicht selbst)."""
        self.status = Pruefstatus.BESTAETIGT
        self.geprueft_am = timezone.localdate()

    def ablehnen(self):
        """Admin lehnt den Antrag ab (speichert nicht selbst)."""
        self.status = Pruefstatus.ABGELEHNT
        self.geprueft_am = timezone.localdate()
