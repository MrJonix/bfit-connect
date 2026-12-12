"""Django-Admin für den Bestand."""
from django.contrib import admin
from django.contrib.gis.admin import GISModelAdmin

from .models import (
    Datenbezug,
    ExterneDatenquelle,
    Gericht,
    Inhaberschaft,
    Oeffnungszeit,
    Restaurant,
    Restaurantbetreiber,
    Speisekarte,
)


class OeffnungszeitInline(admin.TabularInline):
    model = Oeffnungszeit
    extra = 0


class GerichtInline(admin.TabularInline):
    model = Gericht
    extra = 0
    fields = ("name", "preis", "ernaehrungsform", "allergene", "allergene_angegeben",
              "zuletzt_bestaetigt_am")


@admin.register(Restaurant)
class RestaurantAdmin(GISModelAdmin):
    list_display = ("name", "ort", "preisniveau", "betreiberangaben_stand", "moegliche_dublette_von")
    list_filter = ("preisniveau",)
    search_fields = ("name", "ort", "strasse")
    raw_id_fields = ("moegliche_dublette_von",)
    inlines = [OeffnungszeitInline]


@admin.register(Speisekarte)
class SpeisekarteAdmin(admin.ModelAdmin):
    list_display = ("bezeichnung", "restaurant", "stand")
    search_fields = ("restaurant__name",)
    raw_id_fields = ("restaurant",)
    inlines = [GerichtInline]


@admin.register(Gericht)
class GerichtAdmin(admin.ModelAdmin):
    list_display = ("name", "speisekarte", "preis", "ernaehrungsform", "allergene_angegeben",
                    "zuletzt_bestaetigt_am")
    list_filter = ("ernaehrungsform", "allergene_angegeben")
    search_fields = ("name",)
    raw_id_fields = ("speisekarte",)


@admin.register(Oeffnungszeit)
class OeffnungszeitAdmin(admin.ModelAdmin):
    list_display = ("restaurant", "tag", "von", "bis")
    raw_id_fields = ("restaurant",)


@admin.register(ExterneDatenquelle)
class ExterneDatenquelleAdmin(admin.ModelAdmin):
    list_display = ("bezeichnung", "rang", "aktiv", "erlaubte_speicherdauer")


@admin.register(Datenbezug)
class DatenbezugAdmin(admin.ModelAdmin):
    list_display = ("restaurant", "quelle", "externe_kennung", "abgerufen_am")
    list_filter = ("quelle",)
    raw_id_fields = ("restaurant",)


@admin.register(Restaurantbetreiber)
class RestaurantbetreiberAdmin(admin.ModelAdmin):
    list_display = ("name", "user", "kontakt")


@admin.register(Inhaberschaft)
class InhaberschaftAdmin(admin.ModelAdmin):
    list_display = ("restaurant", "betreiber", "status", "beantragt_am", "geprueft_am")
    list_filter = ("status",)
    raw_id_fields = ("restaurant",)
