"""Verwaltungsdialog (SF-02 Prüfung der Inhaberschaft) im Django-Admin.

Prüfung als Vereinfachung nur telefonisch: Der Administrator ruft das Restaurant unter einer selbst
recherchierten Nummer an (nicht unter der vom Betreiber angegebenen) und bestätigt dann hier.
"""
from django.contrib import admin, messages
from django.db import IntegrityError, transaction

from bestand.admin import InhaberschaftAdmin
from bestand.models import Inhaberschaft, Pruefstatus

from .benachrichtigung import pruefergebnis_senden


class InhaberschaftPruefungAdmin(InhaberschaftAdmin):
    list_display = ("restaurant", "restaurant_ort", "betreiber", "betreiber_kontakt", "status", "beantragt_am",
                    "geprueft_am")
    list_filter = ("status",)
    search_fields = ("restaurant__name", "restaurant__ort", "betreiber__name", "betreiber__user__email")
    list_select_related = ("restaurant", "betreiber", "betreiber__user")
    actions = ["inhaberschaft_bestaetigen", "inhaberschaft_ablehnen"]

    @admin.display(description="Ort")
    def restaurant_ort(self, obj):
        return obj.restaurant.ort

    @admin.display(description="Kontakt laut Betreiber (nicht für den Rückruf verwenden)")
    def betreiber_kontakt(self, obj):
        return obj.betreiber.kontakt

    def _pruefen(self, request, queryset, ziel):
        erledigt = 0
        for inhaberschaft in queryset.select_related("restaurant", "betreiber__user"):
            if inhaberschaft.status == ziel:
                self.message_user(request, f"{inhaberschaft}: bereits {inhaberschaft.get_status_display()}.",
                                  messages.WARNING)
                continue
            if ziel == Pruefstatus.BESTAETIGT and Inhaberschaft.objects.filter(
                    restaurant=inhaberschaft.restaurant, status=Pruefstatus.BESTAETIGT).exists():
                self.message_user(
                    request, f"„{inhaberschaft.restaurant}“ hat bereits eine bestätigte Inhaberschaft. "
                             f"Der Antrag von {inhaberschaft.betreiber} bleibt beantragt.", messages.ERROR)
                continue
            if ziel == Pruefstatus.BESTAETIGT:
                inhaberschaft.bestaetigen()
            else:
                inhaberschaft.ablehnen()
            try:
                with transaction.atomic():
                    inhaberschaft.save(update_fields=["status", "geprueft_am"])
            except IntegrityError:  # gleichzeitige Bestätigung durch einen anderen Admin
                self.message_user(request, f"„{inhaberschaft.restaurant}“ wurde gleichzeitig anderweitig "
                                           "bestätigt; nichts geändert.", messages.ERROR)
                continue
            pruefergebnis_senden(inhaberschaft)  # Benachrichtigung erst nach erfolgreichem Speichern
            erledigt += 1
        if erledigt:
            self.message_user(request, f"{erledigt} Inhaberschaft(en) {Pruefstatus(ziel).label}; "
                                       "Betreiber per E-Mail benachrichtigt.", messages.SUCCESS)

    @admin.action(description="Inhaberschaft bestätigen (nach Rückruf)")
    def inhaberschaft_bestaetigen(self, request, queryset):
        self._pruefen(request, queryset, Pruefstatus.BESTAETIGT)

    @admin.action(description="Inhaberschaft ablehnen")
    def inhaberschaft_ablehnen(self, request, queryset):
        self._pruefen(request, queryset, Pruefstatus.ABGELEHNT)


# bestand registriert Inhaberschaft; hier um die Prüfaktionen ergänzen (bestand/ bleibt unverändert)
admin.site.unregister(Inhaberschaft)
admin.site.register(Inhaberschaft, InhaberschaftPruefungAdmin)
