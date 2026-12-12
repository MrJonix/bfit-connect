"""Zentraler Zugriffsschutz für den Betreiberbereich.

Regel {pflegt nur Restaurants mit bestätigter Inhaberschaft}: Ein Restaurant wird nur geliefert, wenn der
angemeldete Benutzer als Betreiber eine bestätigte Inhaberschaft dafür hat. Sonst 404 (nicht 403), damit
nicht erkennbar ist, ob es eine fremde ID gibt.
"""
from django.http import Http404
from django.shortcuts import get_object_or_404

from bestand.models import Gericht, Pruefstatus, Restaurant


def eigene_restaurants(benutzer):
    """Alle Restaurants, die der Benutzer pflegen darf."""
    if not benutzer.is_authenticated:
        return Restaurant.objects.none()
    return Restaurant.objects.filter(
        inhaberschaften__betreiber__user=benutzer,
        inhaberschaften__status=Pruefstatus.BESTAETIGT,
    ).distinct()


def eigenes_restaurant_oder_404(benutzer, restaurant_id):
    return get_object_or_404(eigene_restaurants(benutzer), pk=restaurant_id)


def eigenes_gericht_oder_404(restaurant, gericht_id):
    """Gericht nur, wenn es über seine Speisekarte zu diesem (bereits geprüften) Restaurant gehört."""
    if restaurant is None:
        raise Http404
    return get_object_or_404(Gericht, pk=gericht_id, speisekarte__restaurant=restaurant)


class EigenesRestaurantMixin:
    """Für klassenbasierte Views: self.restaurant aus der URL (restaurant_id), geprüft wie oben."""

    def dispatch(self, request, *args, **kwargs):
        self.restaurant = eigenes_restaurant_oder_404(request.user, kwargs["restaurant_id"])
        return super().dispatch(request, *args, **kwargs)
