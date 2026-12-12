"""Lizenzhinweis für OSM-Daten im Django-Admin (ODbL verlangt die Quellenangabe)."""
from django.contrib import admin

from bestand.admin import ExterneDatenquelleAdmin
from bestand.models import ExterneDatenquelle

from .abgleich import LIZENZHINWEIS_OSM, QUELLE_OSM


class ExterneDatenquelleMitLizenzAdmin(ExterneDatenquelleAdmin):
    list_display = (*ExterneDatenquelleAdmin.list_display, "lizenzhinweis")
    readonly_fields = ("lizenzhinweis",)

    @admin.display(description="Lizenz / Quellenangabe")
    def lizenzhinweis(self, obj):
        return LIZENZHINWEIS_OSM if obj.bezeichnung == QUELLE_OSM else "–"


# bestand registriert die Quelle; hier um den Lizenzhinweis ergänzen (bestand/ bleibt unverändert)
admin.site.unregister(ExterneDatenquelle)
admin.site.register(ExterneDatenquelle, ExterneDatenquelleMitLizenzAdmin)
